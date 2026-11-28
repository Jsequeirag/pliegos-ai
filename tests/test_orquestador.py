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
