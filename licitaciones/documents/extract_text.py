"""Descarga de documentos y extracción de texto por página, con caché en disco y en `doc_paginas`.

- PDF: `pdfplumber` por página + tablas serializadas en Markdown (los baremos suelen ser tablas).
  Si una página tiene menos de `ocr_min_caracteres`, se hace OCR (Tesseract `spa`) sobre la imagen
  renderizada por pdfplumber. Si Tesseract no está instalado, se conserva el texto que haya y se avisa.
- DOCX y HTML: se trocean en "páginas" de ~3.000 caracteres para poder citar.
"""

from __future__ import annotations

import hashlib
import io
import logging
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import url2pathname

import pdfplumber
import requests

from licitaciones.config import Documentos
from licitaciones.models import DocPagina, Documento, RefDocumento

log = logging.getLogger(__name__)

CARACTERES_POR_PAGINA_SIN_PAGINAR = 3000
_EXTENSIONES = {b"%PDF": "pdf", b"PK\x03\x04": "docx"}


class DocumentoNoDescargable(Exception):
    pass


# ── Descarga ─────────────────────────────────────────────────────────────────


@dataclass
class DescargadorDocumentos:
    dir_docs: Path
    user_agent: str = "pliegos-ai/0.1"
    timeout_s: int = 120
    intervalo_s: float = 1.0
    sesion: requests.Session = field(default_factory=requests.Session)
    _ultima: float = 0.0

    def __post_init__(self) -> None:
        self.sesion.headers["User-Agent"] = self.user_agent

    def descargar(self, ref: RefDocumento, carpeta: str) -> tuple[Path, str]:
        """Devuelve (ruta local, sha1). Caché por URL: no se vuelve a descargar.

        Un `file:` (pliego descargado a mano) se lee en su sitio: ni se copia ni se toca la red.
        """
        if ref.url.startswith("file:"):
            return _fichero_local(ref)
        clave = hashlib.sha1(ref.url.encode("utf-8")).hexdigest()
        destino = self.dir_docs / _carpeta_segura(carpeta)
        existentes = [r for r in destino.glob(f"{clave}.*") if r.suffix != ".tmp"] if destino.exists() else []
        if existentes:
            return existentes[0], hashlib.sha1(existentes[0].read_bytes()).hexdigest()

        espera = self.intervalo_s - (time.monotonic() - self._ultima)
        if espera > 0:
            time.sleep(espera)
        self._ultima = time.monotonic()
        log.info("Descargando documento %s (%s)", ref.nombre, ref.tipo)
        try:
            respuesta = self.sesion.get(ref.url, timeout=self.timeout_s)
        except requests.RequestException as exc:
            raise DocumentoNoDescargable(f"{ref.nombre}: {exc}") from exc
        if respuesta.status_code != 200:
            raise DocumentoNoDescargable(f"{ref.nombre}: HTTP {respuesta.status_code}")
        contenido = respuesta.content
        extension = tipo_contenido(contenido)
        if extension is None:
            raise DocumentoNoDescargable(f"{ref.nombre}: el contenido no es PDF, DOCX ni HTML")
        if extension == "html" and es_rechazo(contenido):
            raise DocumentoNoDescargable(f"{ref.nombre}: el servidor rechazó la petición (página 'Request Rejected')")
        destino.mkdir(parents=True, exist_ok=True)
        ruta = destino / f"{clave}.{extension}"
        temporal = ruta.with_suffix(".tmp")
        temporal.write_bytes(contenido)
        temporal.replace(ruta)
        return ruta, hashlib.sha1(contenido).hexdigest()


def _fichero_local(ref: RefDocumento) -> tuple[Path, str]:
    ruta = Path(url2pathname(urlparse(ref.url).path))
    try:
        contenido = ruta.read_bytes()
    except OSError as exc:
        raise DocumentoNoDescargable(f"{ref.nombre}: no se puede leer el fichero local ({exc})") from exc
    if tipo_contenido(contenido) is None:
        raise DocumentoNoDescargable(f"{ref.nombre}: el fichero local no es PDF, DOCX ni HTML")
    return ruta, hashlib.sha1(contenido).hexdigest()


def _carpeta_segura(nombre: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in nombre)[:80] or "sin_expediente"


def es_rechazo(contenido: bytes) -> bool:
    """Página de rechazo del cortafuegos (llega con HTTP 200): nunca debe guardarse como documento."""
    inicio = contenido[:2000].lower()
    return b"request rejected" in inicio or b"the requested url was rejected" in inicio


def tipo_contenido(contenido: bytes) -> str | None:
    for firma, extension in _EXTENSIONES.items():
        if contenido.startswith(firma):
            return extension
    inicio = contenido.lstrip()[:200].lower()
    if inicio.startswith((b"<html", b"<!doctype html")):
        return "html"
    return None


# ── Extracción ───────────────────────────────────────────────────────────────


def tesseract_disponible() -> bool:
    try:
        import pytesseract

        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def extraer_paginas(ruta: Path, cfg: Documentos) -> list[DocPagina]:
    extension = ruta.suffix.lower().lstrip(".")
    if extension == "pdf":
        return _paginas_pdf(ruta, cfg)
    if extension == "docx":
        return _trocear(_texto_docx(ruta), "docx")
    if extension == "html":
        return _trocear(_texto_html(ruta), "html")
    raise ValueError(f"Formato no soportado: {ruta.name}")


def _paginas_pdf(ruta: Path, cfg: Documentos) -> list[DocPagina]:
    paginas: list[DocPagina] = []
    ocr: bool | None = None
    with pdfplumber.open(ruta) as pdf:
        for numero, pagina in enumerate(pdf.pages, start=1):
            texto = pagina.extract_text() or ""
            tablas = [_tabla_markdown(t) for t in pagina.extract_tables() if t]
            if tablas:
                texto = texto + "\n\n" + "\n\n".join(tablas)
            metodo = "pdfplumber"
            if len(texto.strip()) < cfg.ocr_min_caracteres:
                ocr = tesseract_disponible() if ocr is None else ocr
                if ocr:
                    texto, metodo = _ocr(pagina, cfg), "ocr"
                else:
                    log.warning("Página %d de %s sin texto y Tesseract no está instalado: sin OCR", numero, ruta.name)
            paginas.append(DocPagina(pagina=numero, texto=texto, metodo=metodo))  # type: ignore[call-arg]
    return paginas


def _ocr(pagina: Any, cfg: Documentos) -> str:
    import pytesseract

    imagen = pagina.to_image(resolution=cfg.ocr_dpi).original
    return str(pytesseract.image_to_string(imagen, lang=cfg.ocr_idioma))


def _tabla_markdown(filas: list[list[str | None]]) -> str:
    limpias = [[(c or "").replace("\n", " ").strip() for c in fila] for fila in filas]
    ancho = max(len(f) for f in limpias)
    limpias = [f + [""] * (ancho - len(f)) for f in limpias]
    cabecera, *resto = limpias
    lineas = ["| " + " | ".join(cabecera) + " |", "|" + "---|" * ancho]
    lineas += ["| " + " | ".join(f) + " |" for f in resto]
    return "\n".join(lineas)


def _texto_docx(ruta: Path) -> str:
    import docx

    documento = docx.Document(str(ruta))
    partes = [p.text for p in documento.paragraphs]
    for tabla in documento.tables:
        partes.append(_tabla_markdown([[celda.text for celda in fila.cells] for fila in tabla.rows]))
    return "\n".join(partes)


def _texto_html(ruta: Path) -> str:
    from lxml import html

    arbol = html.fromstring(ruta.read_bytes())
    for basura in list(arbol.iter("script", "style")):
        padre = basura.getparent()
        if padre is not None:
            padre.remove(basura)
    return "".join(str(t) for t in arbol.itertext())


def _trocear(texto: str, metodo: str) -> list[DocPagina]:
    lineas = texto.splitlines()
    paginas: list[DocPagina] = []
    actual: list[str] = []
    for linea in lineas:
        actual.append(linea)
        if sum(len(x) for x in actual) >= CARACTERES_POR_PAGINA_SIN_PAGINAR:
            paginas.append(DocPagina(pagina=len(paginas) + 1, texto="\n".join(actual), metodo=metodo))  # type: ignore[call-arg]
            actual = []
    if actual or not paginas:
        paginas.append(DocPagina(pagina=len(paginas) + 1, texto="\n".join(actual), metodo=metodo))  # type: ignore[call-arg]
    return paginas


# ── Caché en SQLite (documentos y doc_paginas) ───────────────────────────────


def guardar_documento(con: sqlite3.Connection, doc: Documento) -> int:
    with con:
        con.execute(
            """
            INSERT INTO documentos (licitacion_id, tipo, nombre, url, sha1, ruta_local, mime, paginas, estado, error)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (licitacion_id, url) DO UPDATE SET
                tipo = excluded.tipo, nombre = excluded.nombre, sha1 = excluded.sha1,
                ruta_local = excluded.ruta_local, mime = excluded.mime, paginas = excluded.paginas,
                estado = excluded.estado, error = excluded.error
            """,
            (
                doc.licitacion_id,
                doc.tipo,
                doc.nombre,
                doc.url,
                doc.sha1,
                str(doc.ruta_local) if doc.ruta_local else None,
                doc.mime,
                doc.paginas,
                doc.estado,
                doc.error,
            ),
        )
    fila = con.execute(
        "SELECT id FROM documentos WHERE licitacion_id = ? AND url = ?", (doc.licitacion_id, doc.url)
    ).fetchone()
    return int(fila["id"])


def paginas_en_cache(con: sqlite3.Connection, documento_id: int) -> list[DocPagina]:
    filas = con.execute("SELECT * FROM doc_paginas WHERE documento_id = ? ORDER BY pagina", (documento_id,)).fetchall()
    return [DocPagina.model_validate(dict(f)) for f in filas]


def obtener_paginas(con: sqlite3.Connection, documento_id: int, ruta: Path, cfg: Documentos) -> list[DocPagina]:
    """Texto por página del documento; la segunda vez sale de `doc_paginas` sin volver a extraer."""
    cacheadas = paginas_en_cache(con, documento_id)
    if cacheadas:
        return cacheadas
    paginas = [p.model_copy(update={"documento_id": documento_id}) for p in extraer_paginas(ruta, cfg)]
    with con:
        con.executemany(
            "INSERT OR REPLACE INTO doc_paginas (documento_id, pagina, texto, metodo, chars) VALUES (?, ?, ?, ?, ?)",
            [(documento_id, p.pagina, p.texto, p.metodo, p.chars) for p in paginas],
        )
    return paginas


def leer_bytes(contenido: bytes) -> io.BytesIO:
    return io.BytesIO(contenido)
