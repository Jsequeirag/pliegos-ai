"""Tests de regresión de la revisión de fallos del 29/11/2026 (uno por fallo corregido)."""

import hashlib
import sqlite3
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import anthropic
import httpx2
import pytest
import requests
import responses
from lxml import etree

from licitaciones.cli import main
from licitaciones.config import Llm, Validador, cargar_config
from licitaciones.db import conectar
from licitaciones.documents.extract_text import DescargadorDocumentos, DocumentoNoDescargable
from licitaciones.extract.validator import _fecha_hora, contrastar
from licitaciones.llm.client import ClienteLlm, LlmError, LlmSalidaInvalida
from licitaciones.models import ExtraccionPliegos, RefDocumento
from licitaciones.normalize.codice import parsear_feed
from licitaciones.orquestador import Contexto, paso_ingest

RAIZ = Path(__file__).resolve().parent
CODICE = RAIZ / "fixtures" / "codice"
MADRID = ZoneInfo("Europe/Madrid")
ESQUEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["ok"],
    "properties": {"ok": {"type": "boolean"}},
}
URL_MENORES = (
    "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1143/contratosMenoresPerfilesContratantes.atom"
)
URL_OPENROUTER = "https://openrouter.ai/api/v1/chat/completions"


def llamar(c: ClienteLlm) -> Any:
    return c.llamar(modelo="claude-haiku-5-5", system="s", contenido="c", esquema=ESQUEMA, max_tokens=100, effort="low")


# ── 1. Contratos menores: cada licitación cuenta una vez ─────────────────────


@responses.activate
def test_menores_no_cuenta_versiones_repetidas(tmp_path: Path) -> None:
    # La misma entrada real (TI, 32.432 €, publicada el 19/11) aparece dos veces, como en el ZIP + feed
    raiz = etree.fromstring((CODICE / "1044_autonomica_ti_menor70k.xml").read_bytes())
    entrada = next(e for e in raiz if etree.QName(e).localname == "entry")
    raiz.append(etree.fromstring(etree.tostring(entrada)))
    responses.add(responses.GET, URL_MENORES, body=etree.tostring(raiz, xml_declaration=True, encoding="UTF-8"))
    cfg = cargar_config(
        RAIZ.parent / "config.yaml",
        [
            f"rutas.datos={tmp_path.as_posix()}",
            f"rutas.base_datos={(tmp_path / 'l.db').as_posix()}",
            "ingesta.modo=feed",
            "ingesta.margen_dias=0",
            "ingesta.peticiones_por_segundo=1000",
            "fuentes.placsp.activa=false",
            "fuentes.agregadas.activa=false",
        ],
    )
    contadores = paso_ingest(Contexto(cfg, date(2026, 11, 19), sin_ia=True))
    assert contadores["menores_ti_del_dia"] == 1


# ── 2. Errores del SDK de Anthropic → LlmError (no tumban la ejecución) ──────


def test_error_de_red_de_anthropic_es_llm_error() -> None:
    def fallar(**_: object) -> None:
        raise anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))

    sdk = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=fallar)))
    cliente = ClienteLlm(conectar(":memory:"), Llm(proveedor="anthropic"), sdk=sdk)
    with pytest.raises(LlmError, match="API de Anthropic"):
        llamar(cliente)


# ── 3. OpenRouter: respuesta no JSON y errores de red poco comunes ───────────


def _openrouter() -> ClienteLlm:
    return ClienteLlm(conectar(":memory:"), Llm(proveedor="openrouter"), api_key="sk-or", espera_reintento_s=0)


@responses.activate
def test_openrouter_200_que_no_es_json() -> None:
    responses.add(responses.POST, URL_OPENROUTER, body="<html>mantenimiento</html>", status=200)
    with pytest.raises(LlmSalidaInvalida):
        llamar(_openrouter())


@responses.activate
def test_openrouter_respuesta_cortada_se_reintenta_y_acaba_en_llm_error() -> None:
    for _ in range(3):
        responses.add(responses.POST, URL_OPENROUTER, body=requests.exceptions.ChunkedEncodingError("cortada"))
    with pytest.raises(LlmError, match="tras reintentos"):
        llamar(_openrouter())
    assert len(responses.calls) == 3


# ── 4 y 5. Caché de documentos: ni rechazos HTML ni temporales a medias ──────


@responses.activate
def test_rechazo_html_al_pedir_un_pliego_no_se_cachea(tmp_path: Path) -> None:
    ref = RefDocumento(tipo="PCAP", nombre="PCAP.pdf", url="https://contrataciondelestado.es/doc?id=9")
    rechazo = b"<html><head><title>Request Rejected</title></head><body>The requested URL was rejected.</body></html>"
    responses.add(responses.GET, ref.url, body=rechazo)
    with pytest.raises(DocumentoNoDescargable, match="rechazó"):
        DescargadorDocumentos(tmp_path, intervalo_s=0).descargar(ref, "X")
    assert not list(tmp_path.rglob("*.html"))


@responses.activate
def test_temporal_a_medias_no_cuenta_como_cache(tmp_path: Path) -> None:
    ref = RefDocumento(tipo="PCAP", nombre="PCAP.pdf", url="https://contrataciondelestado.es/doc?id=10")
    clave = hashlib.sha1(ref.url.encode("utf-8")).hexdigest()
    (tmp_path / "X").mkdir()
    (tmp_path / "X" / f"{clave}.tmp").write_bytes(b"%PDF-1.6 a medias")
    responses.add(
        responses.GET, ref.url, body=(RAIZ / "fixtures" / "pliegos" / "registro_horario_PCAP.pdf").read_bytes()
    )
    ruta, _ = DescargadorDocumentos(tmp_path, intervalo_s=0).descargar(ref, "X")
    assert ruta.suffix == ".pdf" and len(responses.calls) == 1


# ── 7. Un número con punto junto a la fecha no se lee como hora ─────────────────────────


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("22/12/2026, garantía de 1.500 euros", datetime(2026, 12, 22, 0, 0)),  # antes: 1:50
        ("hasta el 22.12.2026 a las 14.00 horas", datetime(2026, 12, 22, 14, 0)),
        ("a las 14:00 horas del 22/12/2026", datetime(2026, 12, 22, 14, 0)),
        ("22/12/2026 23:59", datetime(2026, 12, 22, 23, 59)),
    ],
)
def test_fecha_hora_de_cierre(texto: str, esperado: datetime) -> None:
    assert _fecha_hora(texto) == esperado


def test_importe_junto_a_la_fecha_no_crea_discrepancia_falsa() -> None:
    lic = parsear_feed((CODICE / "643_ti_menor70k_con_nif.xml").read_bytes(), "643").licitaciones[0]
    lic = lic.model_copy(update={"fin_plazo_xml": datetime(2026, 12, 21, 18, 0, tzinfo=MADRID)})
    nulo = {"valor": None, "cita": None, "documento": None, "pagina": None}
    importe_nulo = {"valor": None, "cita": None, "documento": None, "pagina": None}
    ext = ExtraccionPliegos.model_validate(
        {
            "es_ti": {"valor": True, "motivo": "x"},
            "que_piden": {"resumen": "x", "objeto": nulo},
            "cuanto_pagan": {
                "importe_sin_iva": importe_nulo,
                "importe_con_iva": importe_nulo,
                "valor_estimado": importe_nulo,
                "duracion": nulo,
                "prorrogas": nulo,
                "forma_pago": nulo,
            },
            "baremo": {"criterios": [], "formula_precio": nulo, "baja_temeraria": nulo, "total_puntos": None},
            "cierre": {
                "fecha_hora": {"valor": "21/12/2026, garantía 1.500 €", "cita": "x", "documento": "PCAP", "pagina": 5},
                "donde_presentar": nulo,
            },
            "observaciones": "",
        }
    )
    assert contrastar(ext, lic, Validador()) == []


# ── 9. informe-runs es de solo lectura ───────────────────────────────────────


def test_informe_runs_no_crea_registros(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    base = tmp_path / "l.db"
    codigo = main(
        ["--fecha", "2026-11-24", "--paso", "informe-runs", "--config", str(RAIZ.parent / "config.yaml"),
         "--set", f"rutas.base_datos={base.as_posix()}"]
    )  # fmt: skip
    assert codigo == 0
    assert "Sin ejecuciones" in capsys.readouterr().out
    con = sqlite3.connect(base)
    assert con.execute("SELECT COUNT(*) FROM runs").fetchone()[0] == 0


# ── 10. Importes contiguos en una tabla no se funden en un solo número ───────


def test_importe_en_fila_de_tabla_con_varias_cifras() -> None:
    from licitaciones.extract.validator import _numero_en_texto

    fila = "Imports: 14.235,80 2.989,52 17.225,32"  # línea real del PCAP de PR-2027-50
    assert _numero_en_texto(14235.80, fila)
    assert _numero_en_texto(17225.32, fila)
    assert _numero_en_texto(22000.0, "B2. Pressupost base de licitació: 22.000,00 € + 21% IVA")
    assert not _numero_en_texto(4235.80, fila)  # no casa dentro de 14.235,80


def test_importe_con_miles_en_formato_anglosajon() -> None:
    from licitaciones.extract.validator import _numero_en_texto

    # PCAP real de AMT-2027-0009 (AMTEGA): «2.3. Presupuesto base de 29,040.00 €» (IVA incluido)
    assert _numero_en_texto(29040.0, "2.3. Presupuesto base de 29,040.00 €")
    assert _numero_en_texto(9680.0, "2027 9,680.00 €")
    assert not _numero_en_texto(9040.0, "2.3. Presupuesto base de 29,040.00 €")  # no casa dentro de otra cifra
    assert not _numero_en_texto(29.04, "29,040.00")
