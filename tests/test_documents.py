"""Tests de localización de documentos, extracción de texto y selección de páginas (sin red)."""

import sqlite3
from pathlib import Path

import pytest
import responses

from licitaciones.config import Documentos
from licitaciones.db import conectar, upsert_licitacion
from licitaciones.documents import extract_text
from licitaciones.documents.extract_text import (
    DescargadorDocumentos,
    DocumentoNoDescargable,
    guardar_documento,
    obtener_paginas,
    tesseract_disponible,
    tipo_contenido,
)
from licitaciones.documents.locate import (
    documentos_a_leer,
    documentos_en_ficha,
    documentos_manuales,
    necesita_ficha,
)
from licitaciones.extract.pages import componer, seleccionar
from licitaciones.models import Documento, RefDocumento
from licitaciones.normalize.codice import parsear_feed

FIXTURES = Path(__file__).parent / "fixtures"
PCAP = FIXTURES / "pliegos" / "registro_horario_PCAP.pdf"
CFG = Documentos()


def lic(nombre: str = "643_ti_menor70k_con_nif.xml"):  # type: ignore[no-untyped-def]
    return parsear_feed((FIXTURES / "codice" / nombre).read_bytes(), nombre.split("_")[0]).licitaciones[0]


# ── T031: localizar documentos ───────────────────────────────────────────────


def test_documentos_del_xml_en_orden_de_prioridad() -> None:
    docs = documentos_a_leer(lic())
    assert [(d.tipo, d.nombre) for d in docs] == [
        ("PCAP", "PCAP_Registro Horario_Modificado.pdf"),
        ("PPT", "PPT_Registro Horario_PDF.pdf"),
    ]  # AXI.pdf y los "Acuerdo/Informe modificación pliegos" no son anexos de criterios


def test_anexo_de_criterios_se_incluye() -> None:
    docs = documentos_a_leer(lic("643_ti_dir3_antes_que_nif_mayor70k.xml"))
    assert [d.tipo for d in docs][:2] == ["PCAP", "PPT"]
    assert "ANEXO II Proposicion economica.doc" in [d.nombre for d in docs]


@pytest.mark.parametrize(
    "nombre",
    [
        # Nombres reales del 24/11/2026: el PCAP es un pliego tipo y los datos del contrato están en este anexo
        "Cuadro de caracteristicas.pdf",
        "04 ANEXOS PCAP.pdf",
        "Cuadro_Características_Comunicación.pdf",
        "Carátula del contrato.pdf",
        "Quadre de característiques.pdf",
    ],
)
def test_cuadro_de_caracteristicas_y_anexos_del_pcap_se_leen(nombre: str) -> None:
    base = lic()
    anexo = RefDocumento(tipo="ANEXO", nombre=nombre, url="https://x.es/cuadro.pdf")
    docs = documentos_a_leer(base.model_copy(update={"documentos": [*base.documentos, anexo]}))
    assert nombre in [d.nombre for d in docs]


def test_cuadro_de_caracteristicas_va_antes_que_otros_anexos() -> None:
    base = lic()
    nombres = ["Modelo de proposicion.pdf", "Oferta economica.pdf", "Anexos.pdf", "Cuadro de caracteristicas.pdf"]
    anexos = [RefDocumento(tipo="ANEXO", nombre=n, url=f"https://x.es/{i}.pdf") for i, n in enumerate(nombres)]
    docs = documentos_a_leer(base.model_copy(update={"documentos": [*base.documentos, *anexos]}))
    leidos = [d.nombre for d in docs if d.tipo == "ANEXO"]
    assert leidos[0] == "Cuadro de caracteristicas.pdf"
    assert len(leidos) == 3  # max_anexos


def test_sin_pcap_ni_ppt_necesita_ficha() -> None:
    assert necesita_ficha(lic("1044_anulada.xml"))
    assert not necesita_ficha(lic())


def test_documentos_en_ficha_html() -> None:
    # HTML mínimo sintético con la forma de una ficha (solo para probar el análisis de enlaces)
    ficha = """<html><body>
      <a href="/docs/pliego_clausulas.pdf">Pliego de cláusulas administrativas particulares</a>
      <a href="https://x.es/GetDocumentByIdServlet?id=2" title="PPT">Prescripciones técnicas</a>
      <a href="/docs/anexo_criterios.pdf">Anexo criterios de valoración</a>
      <a href="/contacto">Contacto</a>
    </body></html>"""
    docs = documentos_en_ficha(ficha, "https://plataforma.example/ficha/1")
    assert [(d.tipo, d.url) for d in docs] == [
        ("PCAP", "https://plataforma.example/docs/pliego_clausulas.pdf"),
        ("PPT", "https://x.es/GetDocumentByIdServlet?id=2"),
        ("ANEXO", "https://plataforma.example/docs/anexo_criterios.pdf"),
    ]


# ── Pliegos descargados a mano (data/manual/<id>/) ───────────────────────────


def _lic_galicia():  # type: ignore[no-untyped-def]
    return lic().model_copy(
        update={
            "expediente": "PcPG/2026/829652",
            "enlace": "https://www.contratosdegalicia.gal/licitacion?N=829652",
        }
    )


def test_documentos_manuales_por_carpeta(tmp_path: Path) -> None:
    carpeta = tmp_path / "829652"
    carpeta.mkdir()
    for nombre in ("ANEXO.pdf", "PPT.pdf", "PCAP.pdf", "CORRECCION.pdf"):
        (carpeta / nombre).write_bytes(PCAP.read_bytes())
    (carpeta / "notas.txt").write_text("no es un pliego")
    otra = tmp_path / "111111"  # carpeta de otra licitación: se ignora
    otra.mkdir()
    (otra / "PCAP.pdf").write_bytes(PCAP.read_bytes())

    docs = documentos_manuales(_lic_galicia(), tmp_path)

    assert [(d.tipo, d.nombre) for d in docs] == [
        ("PCAP", "PCAP.pdf"),
        ("PPT", "PPT.pdf"),
        ("ANEXO", "ANEXO.pdf"),
        ("OTRO", "CORRECCION.pdf"),
    ]
    assert all(d.url.startswith("file:") for d in docs)


def test_documentos_manuales_sin_carpeta(tmp_path: Path) -> None:
    assert documentos_manuales(_lic_galicia(), tmp_path) == []
    assert documentos_manuales(_lic_galicia(), tmp_path / "no_existe") == []


def test_descarga_de_fichero_local_no_copia_ni_usa_red(tmp_path: Path) -> None:
    carpeta = tmp_path / "manual" / "829652"
    carpeta.mkdir(parents=True)
    (carpeta / "PCAP.pdf").write_bytes(PCAP.read_bytes())
    ref = documentos_manuales(_lic_galicia(), tmp_path / "manual")[0]

    ruta, sha1 = DescargadorDocumentos(tmp_path / "docs", intervalo_s=0).descargar(ref, "X")

    assert ruta == carpeta / "PCAP.pdf" and len(sha1) == 40
    assert not (tmp_path / "docs").exists()


def test_fichero_local_inexistente_o_no_pdf_falla(tmp_path: Path) -> None:
    falso = tmp_path / "PCAP.pdf"
    falso.write_bytes(b"\x01\x02")
    d = DescargadorDocumentos(tmp_path / "docs", intervalo_s=0)
    with pytest.raises(DocumentoNoDescargable):
        d.descargar(RefDocumento(tipo="PCAP", nombre="PCAP.pdf", url=falso.as_uri()), "X")
    with pytest.raises(DocumentoNoDescargable):
        d.descargar(RefDocumento(tipo="PCAP", nombre="x", url=(tmp_path / "no.pdf").as_uri()), "X")


# ── Descarga ─────────────────────────────────────────────────────────────────


@responses.activate
def test_descarga_con_cache_y_tipo(tmp_path: Path) -> None:
    ref = RefDocumento(tipo="PCAP", nombre="PCAP.pdf", url="https://contrataciondelestado.es/doc?id=1")
    responses.add(responses.GET, ref.url, body=PCAP.read_bytes())
    d = DescargadorDocumentos(tmp_path, intervalo_s=0)
    ruta, sha1 = d.descargar(ref, "APLICATIVOREGISTROHORARIO")
    assert ruta.suffix == ".pdf" and len(sha1) == 40
    assert d.descargar(ref, "APLICATIVOREGISTROHORARIO")[0] == ruta
    assert len(responses.calls) == 1


@responses.activate
def test_descarga_html_de_rechazo_falla(tmp_path: Path) -> None:
    ref = RefDocumento(tipo="PCAP", nombre="PCAP.pdf", url="https://contrataciondelestado.es/doc?id=2")
    responses.add(responses.GET, ref.url, body=b"<html><body>Request Rejected</body></html>")
    with pytest.raises(DocumentoNoDescargable):
        DescargadorDocumentos(tmp_path, intervalo_s=0).descargar(ref, "X")
    responses.add(responses.GET, "https://contrataciondelestado.es/doc?id=3", body=b"\x01\x02")
    with pytest.raises(DocumentoNoDescargable):
        DescargadorDocumentos(tmp_path, intervalo_s=0).descargar(
            RefDocumento(tipo="PPT", nombre="x", url="https://contrataciondelestado.es/doc?id=3"), "X"
        )


def test_tipo_contenido() -> None:
    assert tipo_contenido(PCAP.read_bytes()) == "pdf"
    assert tipo_contenido(b"PK\x03\x04resto") == "docx"
    assert tipo_contenido(b"  <!DOCTYPE html><html>") == "html"
    assert tipo_contenido(b"basura") is None


# ── T032: extracción por página con caché ────────────────────────────────────


@pytest.fixture
def con() -> sqlite3.Connection:
    c = conectar(":memory:")
    upsert_licitacion(c, lic())
    return c


def _doc(con: sqlite3.Connection) -> int:
    return guardar_documento(
        con, Documento(licitacion_id=1, tipo="PCAP", nombre="PCAP.pdf", url="u", ruta_local=PCAP, paginas=20)
    )


def test_extraccion_pdf_por_pagina(con: sqlite3.Connection) -> None:
    paginas = obtener_paginas(con, _doc(con), PCAP, CFG)
    assert len(paginas) == 20
    assert "CRITERIOS DE ADJUDICACIÓN" in paginas[7].texto
    assert paginas[7].metodo == "pdfplumber" and paginas[7].chars > 2000


def test_segunda_llamada_no_reextrae(con: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    doc_id = _doc(con)
    primera = obtener_paginas(con, doc_id, PCAP, CFG)

    def prohibido(*_: object, **__: object) -> None:
        raise AssertionError("no debe volver a extraer")

    monkeypatch.setattr(extract_text, "extraer_paginas", prohibido)
    assert obtener_paginas(con, doc_id, PCAP, CFG) == primera


def test_pagina_casi_vacia_va_a_ocr_si_hay_tesseract(con: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    # La portada (pág. 1, 78 caracteres) está por debajo del umbral si se sube a 100
    cfg = CFG.model_copy(update={"ocr_min_caracteres": 100})
    monkeypatch.setattr(extract_text, "tesseract_disponible", lambda: True)
    monkeypatch.setattr(extract_text, "_ocr", lambda pagina, cfg: "TEXTO OCR")
    paginas = extract_text.extraer_paginas(PCAP, cfg)
    assert paginas[0].metodo == "ocr" and paginas[0].texto == "TEXTO OCR"
    assert paginas[1].metodo == "pdfplumber"


def test_sin_tesseract_conserva_el_texto_y_avisa(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    cfg = CFG.model_copy(update={"ocr_min_caracteres": 100})
    monkeypatch.setattr(extract_text, "tesseract_disponible", lambda: False)
    paginas = extract_text.extraer_paginas(PCAP, cfg)
    assert paginas[0].metodo == "pdfplumber"
    assert "Tesseract no está instalado" in caplog.text


@pytest.mark.skipif(not tesseract_disponible(), reason="Tesseract con 'spa' no instalado en esta máquina")
def test_ocr_real_sobre_pagina_renderizada() -> None:
    import pdfplumber

    with pdfplumber.open(PCAP) as pdf:
        texto = extract_text._ocr(pdf.pages[7], CFG)
    assert "criterios" in texto.lower()


# ── T035: selección de páginas ───────────────────────────────────────────────


def _paginas_pcap() -> dict[tuple[str, int], str]:
    import pdfplumber

    with pdfplumber.open(PCAP) as pdf:
        return {("PCAP", i): p.extract_text() or "" for i, p in enumerate(pdf.pages, start=1)}


def test_pliego_corto_se_manda_entero() -> None:
    paginas = _paginas_pcap()
    assert seleccionar(paginas, CFG) == sorted(paginas)


def test_pliego_largo_selecciona_formula_y_baja() -> None:
    paginas = _paginas_pcap()
    cfg = CFG.model_copy(update={"paginas_pliego_corto": 5, "max_paginas_llm": 12})
    seleccion = seleccionar(paginas, cfg)
    assert ("PCAP", 8) in seleccion  # fórmula de precio
    assert ("PCAP", 9) in seleccion  # baja temeraria
    assert ("PCAP", 4) in seleccion  # presupuesto
    assert len(seleccion) <= 12


def test_componer_marca_documento_y_pagina() -> None:
    texto = componer({("PCAP", 8): "Criterio 1", ("PPT", 2): "Objeto"}, [("PCAP", 8), ("PPT", 2)])
    assert texto == "[DOC=PCAP pág=8]\nCriterio 1\n\n[DOC=PPT pág=2]\nObjeto"
