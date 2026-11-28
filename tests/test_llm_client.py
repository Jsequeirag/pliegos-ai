"""Tests del cliente LLM con un SDK falso: nunca hay red."""

import json
import sqlite3
from datetime import date, datetime
from types import SimpleNamespace
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from licitaciones.config import Llm
from licitaciones.db import conectar
from licitaciones.llm.client import ClienteLlm, LlmRechazo, LlmSalidaInvalida, LlmTruncada
from licitaciones.models import Run

ESQUEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["relevante", "confianza", "motivo"],
    "properties": {
        "relevante": {"type": "boolean"},
        "confianza": {"type": "number"},
        "motivo": {"type": "string"},
    },
}
RESPUESTA = {"relevante": True, "confianza": 0.8, "motivo": "Desarrollo de software"}


def respuesta_falsa(
    texto: str = json.dumps(RESPUESTA),
    *,
    stop_reason: str = "end_turn",
    modelo: str = "claude-haiku-5-5",
    entrada: int = 1000,
    salida: int = 200,
    cache_escritura: int = 0,
    cache_lectura: int = 0,
) -> SimpleNamespace:
    return SimpleNamespace(
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=texto)],
        stop_reason=stop_reason,
        stop_details=SimpleNamespace(category="cyber", explanation="x") if stop_reason == "refusal" else None,
        model=modelo,
        usage=SimpleNamespace(
            input_tokens=entrada,
            output_tokens=salida,
            cache_creation_input_tokens=cache_escritura,
            cache_read_input_tokens=cache_lectura,
        ),
    )


class SdkFalso:
    """Imita `anthropic.Anthropic().beta.messages.create` y registra cada llamada."""

    def __init__(self, *respuestas: SimpleNamespace) -> None:
        self.respuestas = list(respuestas) or [respuesta_falsa()]
        self.llamadas: list[dict[str, Any]] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> SimpleNamespace:
        self.llamadas.append(kwargs)
        return self.respuestas[min(len(self.llamadas), len(self.respuestas)) - 1]


@pytest.fixture
def con() -> sqlite3.Connection:
    return conectar(":memory:")


def cliente(con: sqlite3.Connection, sdk: SdkFalso | None, *, sin_ia: bool = False, **cfg: Any) -> ClienteLlm:
    return ClienteLlm(con, Llm(**cfg), sin_ia=sin_ia, sdk=sdk)


def llamar(c: ClienteLlm, contenido: str = "Licitación: portal web", modelo: str = "claude-haiku-5-5") -> Any:
    return c.llamar(
        modelo=modelo, system="Clasifica.", contenido=contenido, esquema=ESQUEMA, max_tokens=4000, effort="low"
    )


# ── Petición ─────────────────────────────────────────────────────────────────


def test_peticion_usa_salida_estructurada_y_system_cacheable(con: sqlite3.Connection) -> None:
    sdk = SdkFalso()
    r = llamar(cliente(con, sdk))
    assert r is not None and r.datos == RESPUESTA and r.desde_cache is False
    kw = sdk.llamadas[0]
    assert kw["model"] == "claude-haiku-5-5"
    assert kw["max_tokens"] == 4000
    assert kw["output_config"] == {"effort": "low", "format": {"type": "json_schema", "schema": ESQUEMA}}
    assert kw["system"] == [{"type": "text", "text": "Clasifica.", "cache_control": {"type": "ephemeral"}}]
    assert kw["messages"] == [{"role": "user", "content": "Licitación: portal web"}]
    assert "fallbacks" not in kw and "betas" not in kw  # Haiku no admite fallback


def test_sonnet_lleva_fallback_ante_rechazo(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(respuesta_falsa(modelo="claude-sonnet-5-5"))
    llamar(cliente(con, sdk), modelo="claude-sonnet-5-5")
    assert sdk.llamadas[0]["fallbacks"] == "default"
    assert sdk.llamadas[0]["betas"] == ["server-side-fallback-2026-07-01"]


def test_fallback_desactivable(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(respuesta_falsa(modelo="claude-sonnet-5-5"))
    llamar(cliente(con, sdk, fallback_rechazo=False), modelo="claude-sonnet-5-5")
    assert "fallbacks" not in sdk.llamadas[0]


# ── Caché ────────────────────────────────────────────────────────────────────


def test_segunda_llamada_igual_sale_de_cache_sin_red_ni_coste(con: sqlite3.Connection) -> None:
    sdk = SdkFalso()
    c = cliente(con, sdk)
    primera = llamar(c)
    segunda = llamar(c)
    assert len(sdk.llamadas) == 1
    assert segunda is not None and segunda.desde_cache is True and segunda.datos == primera.datos
    assert segunda.coste_eur == 0
    assert c.contador["claude-haiku-5-5"].aciertos_cache == 1


def test_cache_persiste_entre_clientes(con: sqlite3.Connection) -> None:
    llamar(cliente(con, SdkFalso()))
    sdk2 = SdkFalso()
    r = llamar(cliente(con, sdk2))
    assert sdk2.llamadas == [] and r is not None and r.desde_cache


def test_contenido_distinto_no_comparte_cache(con: sqlite3.Connection) -> None:
    sdk = SdkFalso()
    c = cliente(con, sdk)
    llamar(c, "Licitación A")
    llamar(c, "Licitación B")
    llamar(c, "Licitación A", modelo="claude-sonnet-5-5")
    assert len(sdk.llamadas) == 3


# ── Modo sin IA ──────────────────────────────────────────────────────────────


def test_sin_ia_no_llama_y_devuelve_none(con: sqlite3.Connection) -> None:
    sdk = SdkFalso()
    c = cliente(con, sdk, sin_ia=True)
    assert llamar(c) is None
    assert sdk.llamadas == []
    assert c.contador["claude-haiku-5-5"].omitidas_sin_ia == 1


def test_sin_ia_aprovecha_la_cache(con: sqlite3.Connection) -> None:
    llamar(cliente(con, SdkFalso()))
    r = llamar(cliente(con, None, sin_ia=True))
    assert r is not None and r.desde_cache and r.datos == RESPUESTA


def test_sin_ia_no_necesita_api_key(con: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llamar(cliente(con, None, sin_ia=True)) is None


# ── Coste y tokens ───────────────────────────────────────────────────────────


def test_coste_incluye_lecturas_y_escrituras_de_cache(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(
        respuesta_falsa(
            modelo="claude-sonnet-5-5", entrada=10_000, salida=2_000, cache_escritura=4_000, cache_lectura=20_000
        )
    )
    c = cliente(con, sdk, eur_por_usd=1.0)
    r = llamar(c, modelo="claude-sonnet-5-5")
    # (10000×2 + 4000×2×1.25 + 20000×2×0.1 + 2000×10) / 1e6 = 0.054 USD
    assert r is not None and r.coste_eur == pytest.approx(0.054)
    assert r.tokens_in == 34_000 and r.tokens_out == 2_000
    total = c.contador["claude-sonnet-5-5"]
    assert total.llamadas == 1 and total.coste_eur == pytest.approx(0.054)


def test_coste_en_euros_usa_tipo_de_cambio(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(respuesta_falsa(entrada=1_000_000, salida=0))
    r = llamar(cliente(con, sdk, eur_por_usd=0.5))
    assert r is not None and r.coste_eur == pytest.approx(0.05)  # 0,10 USD × 0,5


def test_coste_usa_el_modelo_que_respondio_tras_fallback(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(respuesta_falsa(modelo="claude-opus-5-5", entrada=1_000_000, salida=0))
    c = cliente(con, sdk, eur_por_usd=1.0)
    r = llamar(c, modelo="claude-sonnet-5-5")
    assert r is not None and r.modelo == "claude-opus-5-5" and r.coste_eur == pytest.approx(4.0)


def test_volcar_en_run(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(
        respuesta_falsa(entrada=1000, salida=100),
        respuesta_falsa(modelo="claude-sonnet-5-5", entrada=5000, salida=500),
    )
    c = cliente(con, sdk)
    llamar(c, "A")
    llamar(c, "B", modelo="claude-sonnet-5-5")
    run = c.volcar_en_run(Run(fecha_objetivo=date(2026, 11, 24), inicio=datetime(2026, 11, 25, tzinfo=ZoneInfo("UTC"))))
    assert run.tokens_haiku == 1100 and run.tokens_sonnet == 5500
    assert run.coste_eur == pytest.approx(sum(t.coste_eur for t in c.contador.values()))


# ── Errores: se cuentan los tokens, no se guarda en caché ────────────────────


def test_rechazo_lanza_error_con_categoria_y_no_cachea(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(respuesta_falsa(stop_reason="refusal"), respuesta_falsa())
    c = cliente(con, sdk)
    with pytest.raises(LlmRechazo) as exc:
        llamar(c)
    assert exc.value.categoria == "cyber"
    assert c.contador["claude-haiku-5-5"].tokens_out == 200  # se pagó igualmente
    assert llamar(c) is not None and len(sdk.llamadas) == 2  # no quedó en caché


def test_max_tokens_lanza_truncada(con: sqlite3.Connection) -> None:
    with pytest.raises(LlmTruncada):
        llamar(cliente(con, SdkFalso(respuesta_falsa('{"relevante": tr', stop_reason="max_tokens"))))


def test_json_invalido_lanza_salida_invalida(con: sqlite3.Connection) -> None:
    with pytest.raises(LlmSalidaInvalida):
        llamar(cliente(con, SdkFalso(respuesta_falsa("no es json"))))
