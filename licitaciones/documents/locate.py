"""Localiza los documentos a leer de una licitación: PCAP → PPT → anexos (cuadro de características y criterios).

Si el XML no enlaza PCAP ni PPT, se buscan en la ficha oficial de la licitación (S10): la página de
PLACSP o de la plataforma autonómica a la que apunta `enlace`. Solo se sigue ese enlace oficial.

Si una plataforma no enlaza los pliegos en ningún sitio legible por máquina, se pueden descargar a
mano de la ficha oficial y dejarlos en `<rutas.manual>/<identificador>/` (PCAP.pdf, PPT.pdf,
ANEXO*.pdf). `<identificador>` es cualquier parte del expediente o del enlace oficial (p. ej. el
número `N=829652` de Contratos de Galicia). Esos documentos tienen prioridad sobre los demás.
"""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urljoin

from lxml import html

from licitaciones.models import Licitacion, RefDocumento
from licitaciones.texto import normalizar

_ANEXO_CRITERIOS = re.compile(r"criteri|baremo|valoraci|puntuaci|adjudicaci|proposici|oferta economica")
# El PCAP puede ser un pliego tipo: entonces los datos del contrato están en uno de estos anexos.
_ANEXO_DATOS = re.compile(r"(cuadro|quadre).{0,4}(de )?caracter|caratula|anex[oe]s?.{0,12}(pcap|pliego|plec)")
_PCAP = re.compile(r"\bpcap\b|clausulas administrativas|cláusulas administrativas|pliego administrativo|\bpca\b")
_PPT = re.compile(r"\bppt\b|prescripciones tecnicas|pliego tecnico|especificaciones tecnicas")
_DOCUMENTO = re.compile(r"\.(pdf|docx?|odt)(\?|$)|GetDocumentByIdServlet|download|descarga", re.IGNORECASE)


def documentos_a_leer(lic: Licitacion, max_anexos: int = 3) -> list[RefDocumento]:
    """Documentos en orden de prioridad, sin repetir URL."""
    pcap = [d for d in lic.documentos if d.tipo == "PCAP"]
    ppt = [d for d in lic.documentos if d.tipo == "PPT"]
    otros = [(d, normalizar(d.nombre)) for d in lic.documentos if d.tipo in ("ANEXO", "OTRO")]
    anexos = [d for d, nombre in otros if _ANEXO_DATOS.search(nombre)]
    anexos += [d for d, nombre in otros if d not in anexos and _ANEXO_CRITERIOS.search(nombre)]
    vistos: set[str] = set()
    resultado: list[RefDocumento] = []
    for doc in [*pcap, *ppt, *anexos[:max_anexos]]:
        if doc.url not in vistos:
            vistos.add(doc.url)
            resultado.append(doc)
    return resultado


_EXTENSIONES_MANUALES = {".pdf", ".docx", ".html", ".htm"}
_MIN_IDENTIFICADOR = 5  # evita que una carpeta "26" case con cualquier expediente
_ORDEN_TIPO = {"PCAP": 0, "PPT": 1, "ANEXO": 2, "OTRO": 3}


def _tipo_por_nombre(stem: str) -> str:
    nombre = normalizar(stem)
    for tipo in ("PCAP", "PPT", "ANEXO"):
        if nombre.startswith(tipo.lower()):
            return tipo
    return "OTRO"


def documentos_manuales(lic: Licitacion, dir_manual: Path) -> list[RefDocumento]:
    """Pliegos descargados a mano para esta licitación; el tipo sale del nombre del fichero."""
    if not dir_manual.is_dir():
        return []
    referencias = " ".join([lic.expediente, lic.expediente_norm, lic.enlace]).lower()
    docs: list[RefDocumento] = []
    for carpeta in sorted(p for p in dir_manual.iterdir() if p.is_dir()):
        if len(carpeta.name) < _MIN_IDENTIFICADOR or carpeta.name.lower() not in referencias:
            continue
        for fichero in sorted(carpeta.iterdir()):
            if fichero.is_file() and fichero.suffix.lower() in _EXTENSIONES_MANUALES:
                docs.append(
                    RefDocumento.model_validate(
                        {
                            "tipo": _tipo_por_nombre(fichero.stem),
                            "nombre": fichero.name,
                            "url": fichero.resolve().as_uri(),
                        }
                    )
                )
    return sorted(docs, key=lambda d: (_ORDEN_TIPO[d.tipo], d.nombre))


def necesita_ficha(lic: Licitacion) -> bool:
    return not any(d.tipo in ("PCAP", "PPT") for d in lic.documentos)


def documentos_en_ficha(contenido_html: bytes | str, url_ficha: str) -> list[RefDocumento]:
    """Enlaces a pliegos en el HTML de la ficha oficial, clasificados por el texto del enlace."""
    arbol = html.fromstring(contenido_html)
    encontrados: list[RefDocumento] = []
    vistos: set[str] = set()
    for enlace in arbol.iter("a"):
        href = enlace.get("href")
        if not href:
            continue
        texto = normalizar(" ".join(["".join(str(t) for t in enlace.itertext()), enlace.get("title") or "", href]))
        url = urljoin(url_ficha, href)
        if url in vistos or not (_DOCUMENTO.search(href) or "pliego" in texto):
            continue
        if _PCAP.search(texto):
            tipo = "PCAP"
        elif _PPT.search(texto):
            tipo = "PPT"
        elif _ANEXO_DATOS.search(texto) or _ANEXO_CRITERIOS.search(texto) or "anexo" in texto:
            tipo = "ANEXO"
        else:
            continue
        vistos.add(url)
        nombre = re.sub(r"\s+", " ", "".join(str(t) for t in enlace.itertext())).strip() or url
        encontrados.append(RefDocumento.model_validate({"tipo": tipo, "nombre": nombre, "url": url}))
    orden = {"PCAP": 0, "PPT": 1, "ANEXO": 2}
    return sorted(encontrados, key=lambda d: orden[d.tipo])
