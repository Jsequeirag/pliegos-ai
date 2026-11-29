"""Tests del extractor Sonnet con respuesta grabada (sin red) sobre el PCAP real de Registro Horario."""

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pdfplumber
import pytest

from licitaciones.config import cargar_config
from licitaciones.db import conectar
from licitaciones.extract.llm_extractor import SYSTEM, esquema_contrato, extraer
from licitaciones.extract.pages import seleccionar
from licitaciones.extract.validator import validar
from licitaciones.llm.client import ClienteLlm, LlmRechazo, LlmTruncada
from licitaciones.models import ExtraccionPliegos
from licitaciones.normalize.codice import parsear_feed

FIXTURES = Path(__file__).parent / "fixtures"
CONFIG = cargar_config(Path(__file__).resolve().parent.parent / "config.yaml", ["llm.proveedor=anthropic"])
GRABADA = json.loads((FIXTURES / "llm" / "extractor_registro_horario.json").read_text(encoding="utf-8"))
LIC = parsear_feed((FIXTURES / "codice" / "643_ti_menor70k_con_nif.xml").read_bytes(), "643").licitaciones[0]

with pdfplumber.open(FIXTURES / "pliegos" / "registro_horario_PCAP.pdf") as _pdf:
    PAGINAS = {("PCAP", i): p.extract_text() or "" for i, p in enumerate(_pdf.pages, start=1)}


def respuesta(stop_reason: str = "end_turn", datos: dict[str, Any] | None = None) -> SimpleNamespace:
    texto = json.dumps(datos if datos is not None else GRABADA["datos"], ensure_ascii=False)
    return SimpleNamespace(
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=texto)],
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category="cyber", explanation="") if stop_reason == "refusal" else None,
        model=GRABADA["model"],
        usage=SimpleNamespace(**GRABADA["usage"]),
    )


class SdkFalso:
    def __init__(self, r: SimpleNamespace) -> None:
        self.r = r
        self.llamadas: list[dict[str, Any]] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw: Any) -> SimpleNamespace:
        self.llamadas.append(kw)
        return self.r


@pytest.fixture
def con() -> sqlite3.Connection:
    return conectar(":memory:")


def _extraer(con: sqlite3.Connection, sdk: SdkFalso | None, sin_ia: bool = False) -> Any:
    cliente = ClienteLlm(con, CONFIG.llm, sin_ia=sin_ia, sdk=sdk)
    return extraer(LIC, PAGINAS, seleccionar(PAGINAS, CONFIG.documentos), cliente, CONFIG.llm)


def test_respuesta_grabada_valida_contra_el_schema(con: sqlite3.Connection) -> None:
    resultado = _extraer(con, SdkFalso(respuesta()))
    assert resultado is not None
    ext, r = resultado
    assert isinstance(ext, ExtraccionPliegos)
    assert ext.baremo.total_puntos == 100 and len(ext.baremo.criterios) == 2
    assert r.modelo == "claude-sonnet-5-5" and r.coste_eur > 0


def test_peticion_sonnet_con_contrato_y_paginas_marcadas(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(respuesta())
    _extraer(con, sdk)
    kw = sdk.llamadas[0]
    assert kw["model"] == "claude-sonnet-5-5"
    assert kw["max_tokens"] == 16000
    assert kw["output_config"] == {"effort": "medium", "format": {"type": "json_schema", "schema": esquema_contrato()}}
    assert kw["system"][0]["text"] == SYSTEM and kw["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert kw["fallbacks"] == "default"
    contenido = kw["messages"][0]["content"]
    assert contenido.startswith("Expediente: Aplicativo Registro Horario")
    assert "[DOC=PCAP pág=8]" in contenido and "[DOC=PCAP pág=20]" in contenido  # pliego corto: entero


def test_esquema_es_el_contrato_sin_metadatos() -> None:
    esquema = esquema_contrato()
    assert "$schema" not in esquema and esquema["required"] == [
        "que_piden",
        "cuanto_pagan",
        "baremo",
        "cierre",
        "es_ti",
        "observaciones",
    ]


def test_las_citas_de_la_respuesta_grabada_pasan_el_validador(con: sqlite3.Connection) -> None:
    resultado = _extraer(con, SdkFalso(respuesta()))
    assert resultado is not None
    _, no_verificado = validar(resultado[0], PAGINAS, CONFIG.validador)
    assert no_verificado == []


def test_sin_ia_devuelve_none(con: sqlite3.Connection) -> None:
    assert _extraer(con, None, sin_ia=True) is None


def test_rechazo_y_max_tokens(con: sqlite3.Connection) -> None:
    with pytest.raises(LlmRechazo):
        _extraer(con, SdkFalso(respuesta("refusal")))
    with pytest.raises(LlmTruncada):
        _extraer(conectar(":memory:"), SdkFalso(respuesta("max_tokens")))
