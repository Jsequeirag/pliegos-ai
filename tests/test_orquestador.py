"""Integración ingest → filtrar con feed falso (responses) y base de datos temporal: sin red."""

from datetime import date
from pathlib import Path

import responses
from lxml import etree

from licitaciones.config import Config, cargar_config
from licitaciones.db import obtener_decisiones
from licitaciones.orquestador import Contexto, formatear_filtro, paso_filtrar, paso_ingest

RAIZ = Path(__file__).resolve().parent
CODICE = RAIZ / "fixtures" / "codice"
URL = "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom"


def feed(*fixtures: str) -> bytes:
    raiz = etree.fromstring((CODICE / fixtures[0]).read_bytes())
    for nombre in fixtures[1:]:
        raiz.extend(e for e in etree.fromstring((CODICE / nombre).read_bytes()) if etree.QName(e).localname == "entry")
    return etree.tostring(raiz, xml_declaration=True, encoding="UTF-8")


def config(tmp_path: Path) -> Config:
    return cargar_config(
        RAIZ.parent / "config.yaml",
        [
            f"rutas.datos={tmp_path.as_posix()}",
            f"rutas.base_datos={(tmp_path / 'l.db').as_posix()}",
            "ingesta.modo=feed",
            "ingesta.margen_dias=1",
            "ingesta.peticiones_por_segundo=1000",
            "fuentes.agregadas.activa=false",
            "fuentes.menores.activa=false",
            f"fuentes.placsp.url={URL}",
            "llm.proveedor=anthropic",
        ],
    )


@responses.activate
def test_ingest_y_filtrar_del_19_11_sin_ia(tmp_path: Path) -> None:
    responses.add(
        responses.GET,
        URL,
        body=feed("643_ti_menor70k_con_nif.xml", "643_falso_positivo_licencia.xml", "643_ti_con_lotes.xml"),
    )
    cfg = config(tmp_path)
    ctx = Contexto(cfg, date(2026, 11, 26), sin_ia=True)  # ventana desde el 25/11: entran las de updated 27/11
    contadores = paso_ingest(ctx)
    assert contadores["insertada"] == 3 and contadores["peticiones_http"] == 1

    ctx19 = Contexto(cfg, date(2026, 11, 19), sin_ia=True)
    resultado = paso_filtrar(ctx19)
    assert [lic.expediente for lic, _ in resultado.incluidas] == ["Aplicativo Registro Horario"]
    assert resultado.contadores["candidatas"] == 1
    texto = formatear_filtro(resultado, date(2026, 11, 19))
    assert "Aplicativo Registro Horario" in texto and "4.889,25 €" in texto
    run = ctx19.cerrar()
    assert run.contadores["filtrar"]["incluidas"] == 1 and run.fin is not None


@responses.activate
def test_repetir_la_fecha_no_duplica_ni_descarga_paginas_historicas(tmp_path: Path) -> None:
    responses.add(responses.GET, URL, body=feed("643_falso_positivo_licencia.xml", "643_ti_menor70k_con_nif.xml"))
    cfg = config(tmp_path)
    for _ in range(2):
        ctx = Contexto(cfg, date(2026, 11, 24), sin_ia=True)
        contadores = paso_ingest(ctx)
        resultado = paso_filtrar(ctx)
    assert contadores.get("sin_cambios") == 2  # segunda vez: mismas filas
    assert len(responses.calls) == 1  # la cabecera del feed se cachea durante el día
    decisiones = obtener_decisiones(ctx.con, date(2026, 11, 24))
    # Solo la licencia (DOC_CN 24/11) es candidata ese día; tras dos ejecuciones sigue habiendo una decisión
    assert len(decisiones) == 1
    assert decisiones[0].estado == "descartar" and decisiones[0].senal_ti is False
    assert resultado.incluidas == [] and resultado.descartes_relevantes == []


# ── docs → extraer → validar (T037) y errores parciales (T052) ───────────────

import json as _json  # noqa: E402
import re as _re  # noqa: E402
from types import SimpleNamespace as _NS  # noqa: E402

from licitaciones.db import obtener_extraccion  # noqa: E402
from licitaciones.llm.client import ClienteLlm  # noqa: E402
from licitaciones.orquestador import paso_docs, paso_extraer  # noqa: E402

PLIEGOS = RAIZ / "fixtures" / "pliegos"
GRABADA = _json.loads((RAIZ / "fixtures" / "llm" / "extractor_registro_horario.json").read_text(encoding="utf-8"))


class _SdkSonnet:
    def __init__(self) -> None:
        self.llamadas = 0
        self.beta = _NS(messages=_NS(create=self._create))

    def _create(self, **_: object) -> _NS:
        self.llamadas += 1
        texto = _json.dumps(GRABADA["datos"], ensure_ascii=False)
        return _NS(
            content=[_NS(type="text", text=texto)],
            stop_reason="end_turn",
            stop_details=None,
            model="claude-sonnet-5-5",
            usage=_NS(**GRABADA["usage"]),
        )


def _preparar(tmp_path: Path, ppt: bytes) -> Contexto:
    responses.add(responses.GET, URL, body=feed("643_ti_menor70k_con_nif.xml"))
    responses.add(
        responses.GET,
        _re.compile(r".*DocumentIdParam=ArZL.*"),
        body=(PLIEGOS / "registro_horario_PCAP.pdf").read_bytes(),
    )
    responses.add(responses.GET, _re.compile(r".*DocumentIdParam=5n5Q.*"), body=ppt)
    cfg = config(tmp_path)
    paso_ingest(Contexto(cfg, date(2026, 11, 26), sin_ia=True))
    ctx = Contexto(cfg, date(2026, 11, 19), sin_ia=True)
    paso_filtrar(ctx)
    return ctx


@responses.activate
def test_docs_extraer_validar_y_guardar(tmp_path: Path) -> None:
    ctx = _preparar(tmp_path, (PLIEGOS / "registro_horario_PPT.pdf").read_bytes())
    assert paso_docs(ctx) == {"documentos_ok": 2}
    sdk = _SdkSonnet()
    ctx.sin_ia = False
    ctx._cliente = ClienteLlm(ctx.con, ctx.config.llm, sdk=sdk)
    assert paso_extraer(ctx) == {"extraidas": 1}
    extraccion = obtener_extraccion(ctx.con, 1)
    assert extraccion is not None
    assert extraccion.no_verificado == [] and extraccion.discrepancias == []
    assert extraccion.excluida_por_pliego is False
    assert extraccion.datos.baremo.formula_precio.valor is not None
    # Repetir: misma extracción, 0 llamadas nuevas al LLM (SC-05)
    paso_extraer(ctx)
    assert sdk.llamadas == 1


@responses.activate
def test_pdf_corrupto_no_para_el_lote(tmp_path: Path) -> None:
    ctx = _preparar(tmp_path, b"%PDF-1.6 esto no es un PDF completo")
    contadores = paso_docs(ctx)
    assert contadores == {"documentos_ok": 1, "documentos_error": 1}
    assert any(e.etapa == "docs" for e in ctx.run.errores)
    estado = ctx.con.execute("SELECT estado FROM documentos WHERE tipo = 'PPT'").fetchone()["estado"]
    assert estado == "error"
    # El PDF ilegible se borra de la caché: la próxima ejecución lo vuelve a descargar
    assert len(list((tmp_path / "docs").rglob("*.pdf"))) == 1  # solo queda el PCAP bueno


@responses.activate
def test_extraer_sin_ia_no_llama(tmp_path: Path) -> None:
    ctx = _preparar(tmp_path, (PLIEGOS / "registro_horario_PPT.pdf").read_bytes())
    paso_docs(ctx)
    assert paso_extraer(ctx) == {"omitidas_sin_ia": 1}
