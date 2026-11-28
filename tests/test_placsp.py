"""Tests de la ingesta con un servidor HTTP falso (`responses`): nunca hay red."""

import io
import zipfile
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import responses
from lxml import etree

from licitaciones.config import Fuente, Ingesta
from licitaciones.ingest.placsp import (
    Descargador,
    ErrorDescarga,
    Limitador,
    codigo_fuente,
    ingerir_fuente,
    meses_entre,
    url_zip,
)

MADRID = ZoneInfo("Europe/Madrid")
CODICE = Path(__file__).parent / "fixtures" / "codice"
ATOM = "http://www.w3.org/2005/Atom"
BASE = "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643"
URL = f"{BASE}/licitacionesPerfilesContratanteCompleto3.atom"
P2 = f"{BASE}/licitacionesPerfilesContratanteCompleto3_20261127_160000.atom"
P3 = f"{BASE}/licitacionesPerfilesContratanteCompleto3_20261127_120000.atom"


def pagina(fixtures: list[str], siguiente: str | None = None) -> bytes:
    """Página ATOM con las entradas reales de varios fixtures y enlace rel=next opcional."""
    raiz = etree.fromstring((CODICE / fixtures[0]).read_bytes())
    for nombre in fixtures[1:]:
        raiz.extend(e for e in etree.fromstring((CODICE / nombre).read_bytes()) if etree.QName(e).localname == "entry")
    if siguiente:
        raiz.insert(0, etree.Element(f"{{{ATOM}}}link", href=siguiente, rel="next"))
    return etree.tostring(raiz, xml_declaration=True, encoding="UTF-8")


# updated: dir3 28/11 15:26 · lotes 27/11 15:38 · ideal 27/11 14:56 · boe 27/11 21:02
PAGINA1 = pagina(["643_ti_dir3_antes_que_nif_mayor70k.xml"], P2)
PAGINA2 = pagina(["643_ti_con_lotes.xml", "643_ti_menor70k_con_nif.xml"], P3)
PAGINA3 = pagina(["643_ti_rectificada_boe.xml"])


@pytest.fixture
def descargador(tmp_path: Path) -> Descargador:
    config = Ingesta(peticiones_por_segundo=1000, reintentos=2)
    return Descargador(config, tmp_path / "raw", espera_min_s=0, hoy=lambda: date(2026, 11, 28))


def _registrar_feed() -> None:
    responses.add(responses.GET, URL, body=PAGINA1)
    responses.add(responses.GET, P2, body=PAGINA2)
    responses.add(responses.GET, P3, body=PAGINA3)


@responses.activate
def test_paginacion_para_al_pasar_la_fecha(descargador: Descargador) -> None:
    _registrar_feed()
    hasta = datetime(2026, 11, 27, 15, 0, tzinfo=MADRID)
    paginas = list(descargador.recorrer_feed(URL, "643", hasta))
    assert len(paginas) == 2  # la página 2 llega a las 14:56 < 15:00: no se pide la 3
    assert [r.request.url for r in responses.calls] == [URL, P2]
    expedientes = [lic.expediente for p in paginas for lic in p.licitaciones]
    assert expedientes == ["C152/26G7283/2026", "SER/2026/0000006733", "Aplicativo Registro Horario"]


@responses.activate
def test_cache_evita_descargar_de_nuevo(descargador: Descargador) -> None:
    _registrar_feed()
    hasta = datetime(2026, 11, 27, 15, 0, tzinfo=MADRID)
    list(descargador.recorrer_feed(URL, "643", hasta))
    list(descargador.recorrer_feed(URL, "643", hasta))
    assert len(responses.calls) == 2
    assert len(list((descargador.dir_raw / "643").glob("*.atom"))) == 2


@responses.activate
def test_cabecera_del_feed_se_vuelve_a_pedir_otro_dia(descargador: Descargador) -> None:
    _registrar_feed()
    hasta = datetime(2026, 11, 27, 15, 0, tzinfo=MADRID)
    list(descargador.recorrer_feed(URL, "643", hasta))
    descargador.hoy = lambda: date(2026, 11, 29)
    list(descargador.recorrer_feed(URL, "643", hasta))
    # la cabecera (mutable) se pide otra vez; la página histórica P2 sale de caché
    assert [r.request.url for r in responses.calls] == [URL, P2, URL]


@responses.activate
def test_forzar_ignora_la_cache(descargador: Descargador) -> None:
    _registrar_feed()
    hasta = datetime(2026, 11, 27, 15, 0, tzinfo=MADRID)
    list(descargador.recorrer_feed(URL, "643", hasta))
    descargador.forzar = True
    list(descargador.recorrer_feed(URL, "643", hasta))
    assert len(responses.calls) == 4


@responses.activate
def test_pagina_truncada_se_reintenta_y_no_se_cachea_rota(descargador: Descargador) -> None:
    responses.add(responses.GET, P3, body=PAGINA3[: len(PAGINA3) // 2])
    responses.add(responses.GET, P3, body=PAGINA3)
    feed = descargador.pagina(P3, "643")
    assert [lic.expediente for lic in feed.licitaciones] == ["2.25/04110.0305"]
    assert len(responses.calls) == 2
    cacheado = next((descargador.dir_raw / "643").glob("*.atom")).read_bytes()
    assert cacheado == PAGINA3


@responses.activate
def test_error_500_se_reintenta(descargador: Descargador) -> None:
    responses.add(responses.GET, P3, status=503)
    responses.add(responses.GET, P3, body=PAGINA3)
    assert descargador.pagina(P3, "643").licitaciones
    assert len(responses.calls) == 2


@responses.activate
def test_agota_reintentos_y_lanza_error(descargador: Descargador) -> None:
    for _ in range(3):
        responses.add(responses.GET, P3, status=500)
    with pytest.raises(ErrorDescarga):
        descargador.pagina(P3, "643")
    assert len(responses.calls) == 3  # 1 + 2 reintentos
    assert not (descargador.dir_raw / "643").exists()


@responses.activate
def test_404_no_se_reintenta(descargador: Descargador) -> None:
    responses.add(responses.GET, P3, status=404)
    with pytest.raises(ErrorDescarga):
        descargador.pagina(P3, "643")
    assert len(responses.calls) == 1


def test_limitador_espera_entre_peticiones() -> None:
    tiempos = iter([0.0, 0.0, 0.3, 1.0, 1.0])
    esperas: list[float] = []
    limitador = Limitador(1.0, reloj=lambda: next(tiempos), dormir=esperas.append)
    limitador.esperar()  # primera: no espera
    limitador.esperar()  # 0,3 s después: espera 0,7 s
    assert esperas == [pytest.approx(0.7)]


# ── ZIP mensual y modo auto ──────────────────────────────────────────────────


def _zip(paginas: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archivo:
        for nombre, contenido in paginas.items():
            archivo.writestr(nombre, contenido)
    return buffer.getvalue()


def test_url_zip_y_meses() -> None:
    assert url_zip(URL, 2026, 11) == f"{BASE}/licitacionesPerfilesContratanteCompleto3_202611.zip"
    assert meses_entre(date(2026, 10, 30), date(2026, 11, 2)) == [(2026, 10), (2026, 11)]
    assert meses_entre(date(2026, 12, 30), date(2027, 1, 2)) == [(2026, 12), (2027, 1)]
    assert codigo_fuente(URL, "placsp") == "643"


@responses.activate
def test_modo_zip_lee_las_paginas_del_zip(descargador: Descargador) -> None:
    responses.add(responses.GET, url_zip(URL, 2026, 11), body=_zip({"a.atom": PAGINA2, "b.atom": PAGINA3}))
    paginas = list(ingerir_fuente(descargador, "placsp", Fuente(url=URL), date(2026, 11, 27), "zip", margen_dias=0))
    assert len(paginas) == 2
    assert len(responses.calls) == 1


@responses.activate
def test_modo_auto_zip_mas_feed_vivo_solo_lo_posterior(descargador: Descargador) -> None:
    # El ZIP llega hasta el 27/11 21:02 (boe); el feed vivo se recorre solo hasta ese momento
    responses.add(responses.GET, url_zip(URL, 2026, 11), body=_zip({"a.atom": PAGINA3}))
    _registrar_feed()
    paginas = list(ingerir_fuente(descargador, "placsp", Fuente(url=URL), date(2026, 11, 24), "auto", margen_dias=3))
    pedidas = [r.request.url for r in responses.calls]
    # P1 empieza el 28/11 15:26 (posterior al ZIP) → se pide P2, que baja a 27/11 15:38 < 21:02 → no se pide P3
    assert pedidas == [url_zip(URL, 2026, 11), URL, P2]
    assert len(paginas) == 3


@responses.activate
def test_zip_inexistente_no_rompe_el_modo_auto(descargador: Descargador) -> None:
    responses.add(responses.GET, url_zip(URL, 2026, 11), status=404)
    _registrar_feed()
    paginas = list(ingerir_fuente(descargador, "placsp", Fuente(url=URL), date(2026, 11, 27), "auto", margen_dias=0))
    assert len(paginas) == 3  # sin ZIP, el feed se recorre hasta el inicio del 27/11


@responses.activate
def test_user_agent_propio_sustituye_al_de_requests(descargador: Descargador) -> None:
    responses.add(responses.GET, P3, body=PAGINA3)
    descargador.pagina(P3, "643")
    assert responses.calls[0].request.headers["User-Agent"] == "pliegos-ai/0.1"


@responses.activate
def test_rechazo_html_del_cortafuegos_no_se_cachea(descargador: Descargador) -> None:
    rechazo = b"<html><head><title>Request Rejected</title></head><body>The requested URL was rejected.</body></html>"
    responses.add(responses.GET, url_zip(URL, 2026, 11), body=rechazo)
    with pytest.raises(ErrorDescarga, match="rechaz"):
        descargador._obtener(url_zip(URL, 2026, 11), "643", "zip", mutable=True, validar=True)
    assert len(responses.calls) == 1  # no se insiste: es un bloqueo, no un fallo temporal
    assert not (descargador.dir_raw / "643").exists()


@responses.activate
def test_zip_truncado_se_reintenta(descargador: Descargador) -> None:
    bueno = _zip({"a.atom": PAGINA3})
    responses.add(responses.GET, url_zip(URL, 2026, 11), body=b"esto no es un zip")
    responses.add(responses.GET, url_zip(URL, 2026, 11), body=bueno)
    paginas = list(descargador.zip_mensual(URL, "643", 2026, 11))
    assert len(paginas) == 1 and len(responses.calls) == 2
