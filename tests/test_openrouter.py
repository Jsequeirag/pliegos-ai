"""Tests del proveedor OpenRouter con servidor HTTP falso (responses): nunca hay red."""

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest
import responses

from licitaciones.config import Llm, cargar_config
from licitaciones.db import conectar
from licitaciones.llm.client import ClienteLlm, LlmError, LlmRechazo, LlmSalidaInvalida, LlmTruncada

RAIZ = Path(__file__).resolve().parent.parent
URL = "https://openrouter.ai/api/v1/chat/completions"
ESQUEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["relevante"],
    "properties": {"relevante": {"type": "boolean"}},
}


def cuerpo(
    contenido: str | None = '{"relevante": true}',
    *,
    finish: str = "stop",
    modelo: str = "anthropic/claude-haiku-5.5",
    coste: float | None = 0.0002,
    refusal: str | None = None,
) -> dict[str, Any]:
    usage: dict[str, Any] = {
        "prompt_tokens": 1500,
        "completion_tokens": 120,
        "total_tokens": 1620,
        "prompt_tokens_details": {"cached_tokens": 1000, "cache_write_tokens": 0},
        "completion_tokens_details": {"reasoning_tokens": 0},
    }
    if coste is not None:
        usage["cost"] = coste
    return {
        "id": "gen-123",
        "model": modelo,
        "choices": [
            {
                "finish_reason": finish,
                "native_finish_reason": finish,
                "message": {"role": "assistant", "content": contenido, "refusal": refusal},
            }
        ],
        "usage": usage,
    }


@pytest.fixture
def con() -> sqlite3.Connection:
    return conectar(":memory:")


def cliente(
    con: sqlite3.Connection, *, clave: str | None = "sk-or-prueba", sin_ia: bool = False, **cfg: Any
) -> ClienteLlm:
    config = Llm(**{"proveedor": "openrouter", "eur_por_usd": 1.0, **cfg})
    return ClienteLlm(con, config, sin_ia=sin_ia, api_key=clave, espera_reintento_s=0)


def llamar(c: ClienteLlm, modelo: str = "claude-haiku-5-5", contenido: str = "Licitación A") -> Any:
    return c.llamar(
        modelo=modelo, system="Clasifica.", contenido=contenido, esquema=ESQUEMA, max_tokens=4000, effort="low"
    )


@responses.activate
def test_peticion_con_modelo_traducido_schema_y_cache(con: sqlite3.Connection) -> None:
    responses.add(responses.POST, URL, json=cuerpo())
    r = llamar(cliente(con))
    assert r.datos == {"relevante": True} and r.desde_cache is False
    peticion = json.loads(responses.calls[0].request.body)
    assert peticion["model"] == "anthropic/claude-haiku-5.5"
    assert peticion["max_tokens"] == 4000
    assert peticion["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "respuesta", "strict": True, "schema": ESQUEMA},
    }
    assert peticion["provider"] == {"require_parameters": True}
    assert peticion["messages"][0] == {
        "role": "system",
        "content": [{"type": "text", "text": "Clasifica.", "cache_control": {"type": "ephemeral"}}],
    }
    assert peticion["messages"][1] == {"role": "user", "content": "Licitación A"}
    cabeceras = responses.calls[0].request.headers
    assert cabeceras["Authorization"] == "Bearer sk-or-prueba" and cabeceras["X-Title"] == "pliegos-ai"


@responses.activate
def test_coste_real_de_openrouter_y_tokens(con: sqlite3.Connection) -> None:
    responses.add(responses.POST, URL, json=cuerpo(coste=0.0002))
    c = cliente(con, eur_por_usd=0.5)
    r = llamar(c)
    assert r.coste_eur == pytest.approx(0.0001)  # usage.cost (USD) × tipo de cambio
    assert r.modelo == "claude-haiku-5-5"  # nombre canónico para precios y contadores
    assert r.tokens_in == 1500 and r.tokens_out == 120
    assert c.contador["claude-haiku-5-5"].llamadas == 1


@responses.activate
def test_sin_cost_calcula_con_precios(con: sqlite3.Connection) -> None:
    responses.add(responses.POST, URL, json=cuerpo(coste=None, modelo="anthropic/claude-sonnet-5.5"))
    r = llamar(cliente(con), modelo="claude-sonnet-5-5")
    # 500×2 + 1000×2×0,1 + 120×10 = 2400 → /1e6
    assert r.coste_eur == pytest.approx(0.0024)


@responses.activate
def test_segunda_llamada_sale_de_cache(con: sqlite3.Connection) -> None:
    responses.add(responses.POST, URL, json=cuerpo())
    c = cliente(con)
    llamar(c)
    r = llamar(c)
    assert r.desde_cache and len(responses.calls) == 1


@responses.activate
def test_reintenta_429_y_5xx(con: sqlite3.Connection) -> None:
    responses.add(responses.POST, URL, status=429, json={"error": {"message": "rate"}})
    responses.add(responses.POST, URL, status=502, json={"error": {"message": "bad gateway"}})
    responses.add(responses.POST, URL, json=cuerpo())
    assert llamar(cliente(con)).datos == {"relevante": True}
    assert len(responses.calls) == 3


@responses.activate
def test_error_400_no_se_reintenta(con: sqlite3.Connection) -> None:
    responses.add(responses.POST, URL, status=400, json={"error": {"message": "structured outputs not supported"}})
    with pytest.raises(LlmError, match="HTTP 400"):
        llamar(cliente(con))
    assert len(responses.calls) == 1


@responses.activate
def test_finish_length_es_truncada(con: sqlite3.Connection) -> None:
    responses.add(responses.POST, URL, json=cuerpo('{"rel', finish="length"))
    with pytest.raises(LlmTruncada):
        llamar(cliente(con))


@responses.activate
def test_content_filter_o_refusal_es_rechazo(con: sqlite3.Connection) -> None:
    responses.add(responses.POST, URL, json=cuerpo(None, finish="content_filter"))
    responses.add(responses.POST, URL, json=cuerpo(None, refusal="No puedo ayudar con eso"))
    c = cliente(con)
    with pytest.raises(LlmRechazo):
        llamar(c, contenido="A")
    with pytest.raises(LlmRechazo):
        llamar(c, contenido="B")
    assert c.contador["claude-haiku-5-5"].llamadas == 2  # se pagaron igualmente


@responses.activate
def test_json_invalido(con: sqlite3.Connection) -> None:
    responses.add(responses.POST, URL, json=cuerpo("no es json"))
    with pytest.raises(LlmSalidaInvalida):
        llamar(cliente(con))


def test_sin_clave_avisa(con: sqlite3.Connection) -> None:
    with pytest.raises(LlmError, match="OPENROUTER_API_KEY"):
        llamar(cliente(con, clave=None))


def test_sin_ia_no_necesita_clave(con: sqlite3.Connection) -> None:
    assert llamar(cliente(con, clave=None, sin_ia=True)) is None


def test_config_del_repo_usa_openrouter_y_traduce_modelos() -> None:
    config = cargar_config(RAIZ / "config.yaml")
    assert config.llm.proveedor == "openrouter"
    assert config.llm.modelos_openrouter["claude-sonnet-5-5"] == "anthropic/claude-sonnet-5.5"
    assert config.llm.modelos_openrouter["claude-haiku-5-5"] == "anthropic/claude-haiku-5.5"


def test_clave_openrouter_desde_entorno(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-entorno")
    config = cargar_config(None)
    assert config.openrouter_api_key is not None
    assert config.openrouter_api_key.get_secret_value() == "sk-or-entorno"
