"""Tests del clasificador Haiku con respuestas grabadas (tests/fixtures/llm/): nunca hay red."""

import json
import sqlite3
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from licitaciones.config import Llm, cargar_config
from licitaciones.db import conectar
from licitaciones.filter.llm_classifier import ESQUEMA, SYSTEM, clasificar
from licitaciones.filter.rules import evaluar
from licitaciones.llm.client import ClienteLlm
from licitaciones.models import Decision, Licitacion
from licitaciones.normalize.codice import parsear_feed

RAIZ = Path(__file__).resolve().parent
CONFIG = cargar_config(RAIZ.parent / "config.yaml", ["llm.proveedor=anthropic"])
GRABADA = json.loads((RAIZ / "fixtures" / "llm" / "clasificador_ejemplo.json").read_text(encoding="utf-8"))


def respuesta(datos: dict[str, Any] = GRABADA) -> SimpleNamespace:
    def ns(x: Any) -> Any:
        if isinstance(x, dict):
            return SimpleNamespace(**{k: ns(v) for k, v in x.items()})
        if isinstance(x, list):
            return [ns(v) for v in x]
        return x

    r = ns({k: v for k, v in datos.items() if not k.startswith("_")})
    r.stop_details = None
    return r


class SdkFalso:
    def __init__(self, *respuestas: SimpleNamespace) -> None:
        self.respuestas = list(respuestas)
        self.llamadas: list[dict[str, Any]] = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: Any) -> SimpleNamespace:
        self.llamadas.append(kwargs)
        return self.respuestas.pop(0)


def dudosas(*titulos: str) -> list[tuple[Licitacion, Decision]]:
    base = parsear_feed(
        (RAIZ / "fixtures" / "codice" / "643_ti_menor70k_con_nif.xml").read_bytes(), "643"
    ).licitaciones[0]
    pares = []
    for i, titulo in enumerate(titulos):
        lic = base.model_copy(update={"id": i + 1, "titulo": titulo, "cpv": ["79000000"]})
        decision = evaluar(lic, date(2026, 11, 19), CONFIG.filtro)
        assert decision.estado == "dudoso", titulo
        pares.append((lic, decision))
    return pares


TRES = ("Nueva página web municipal", "Alquiler de plataforma de trabajo", "Gestión con aplicación de citas")


@pytest.fixture
def con() -> sqlite3.Connection:
    return conectar(":memory:")


def test_resuelve_cada_dudosa_segun_relevancia_y_umbral(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(respuesta())
    decisiones = clasificar(dudosas(*TRES), ClienteLlm(con, CONFIG.llm, sdk=sdk), CONFIG.llm)
    assert [d.estado for d in decisiones] == ["incluir", "descartar", "incluir"]
    assert decisiones[0].llm_confianza == 0.9 and decisiones[0].llm_motivo == "Desarrollo de la web municipal"
    assert "confianza baja" in decisiones[2].motivos[-1]  # 0,3 < 0,5: se incluye
    assert all(d.senal_ti for d in decisiones)  # la descartada va a Descartes relevantes
    assert len(sdk.llamadas) == 1


def test_peticion_usa_haiku_esquema_y_prompt_ante_la_duda(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(respuesta())
    clasificar(dudosas(*TRES), ClienteLlm(con, CONFIG.llm, sdk=sdk), CONFIG.llm)
    kw = sdk.llamadas[0]
    assert kw["model"] == "claude-haiku-5-5"
    assert kw["output_config"]["format"]["schema"] == ESQUEMA
    assert kw["output_config"]["effort"] == "low"
    assert "Ante la duda, relevante=true" in SYSTEM
    fichas = json.loads(kw["messages"][0]["content"])
    assert [f["id"] for f in fichas] == [0, 1, 2]
    assert fichas[0]["titulo"] == "Nueva página web municipal" and fichas[0]["cpv"] == ["79000000"]


def test_umbral_configurable(con: sqlite3.Connection) -> None:
    config = CONFIG.llm.model_copy(update={"umbral_confianza": 0.99})
    decisiones = clasificar(dudosas(*TRES), ClienteLlm(con, config, sdk=SdkFalso(respuesta())), config)
    assert decisiones[1].estado == "incluir"  # 0,95 < 0,99


def test_lotes_de_tamano_configurable(con: sqlite3.Connection) -> None:
    config = CONFIG.llm.model_copy(update={"lote_clasificador": 2})
    r1 = {**GRABADA, "content": [{"type": "text", "text": json.dumps({"resultados": [
        {"id": 0, "relevante": True, "confianza": 0.9, "motivo": "a"},
        {"id": 1, "relevante": False, "confianza": 0.9, "motivo": "b"}]})}]}  # fmt: skip
    r2 = {**GRABADA, "content": [{"type": "text", "text": json.dumps({"resultados": [
        {"id": 0, "relevante": True, "confianza": 0.8, "motivo": "c"}]})}]}  # fmt: skip
    sdk = SdkFalso(respuesta(r1), respuesta(r2))
    decisiones = clasificar(dudosas(*TRES), ClienteLlm(con, config, sdk=sdk), config)
    assert [d.estado for d in decisiones] == ["incluir", "descartar", "incluir"]
    assert len(sdk.llamadas) == 2


def test_sin_ia_incluye_todas(con: sqlite3.Connection) -> None:
    decisiones = clasificar(dudosas(*TRES), ClienteLlm(con, CONFIG.llm, sin_ia=True), CONFIG.llm)
    assert [d.estado for d in decisiones] == ["incluir"] * 3
    assert all("sin IA" in d.motivos[-1] for d in decisiones)


def test_segunda_ejecucion_sale_de_cache(con: sqlite3.Connection) -> None:
    sdk = SdkFalso(respuesta())
    cliente = ClienteLlm(con, CONFIG.llm, sdk=sdk)
    primera = clasificar(dudosas(*TRES), cliente, CONFIG.llm)
    segunda = clasificar(dudosas(*TRES), ClienteLlm(con, CONFIG.llm, sin_ia=True), CONFIG.llm)
    assert [d.estado for d in segunda] == [d.estado for d in primera]
    assert len(sdk.llamadas) == 1


def test_resultado_ausente_se_incluye(con: sqlite3.Connection) -> None:
    incompleta = {**GRABADA, "content": [{"type": "text", "text": json.dumps({"resultados": [
        {"id": 1, "relevante": False, "confianza": 0.99, "motivo": "x"}]})}]}  # fmt: skip
    decisiones = clasificar(
        dudosas(*TRES), ClienteLlm(con, CONFIG.llm, sdk=SdkFalso(respuesta(incompleta))), CONFIG.llm
    )
    assert [d.estado for d in decisiones] == ["incluir", "descartar", "incluir"]
    assert "no devolvió" in decisiones[0].motivos[-1]


def test_rechazo_de_la_api_incluye_todas(con: sqlite3.Connection) -> None:
    rechazo = {**GRABADA, "stop_reason": "refusal"}
    decisiones = clasificar(dudosas(*TRES), ClienteLlm(con, CONFIG.llm, sdk=SdkFalso(respuesta(rechazo))), CONFIG.llm)
    assert [d.estado for d in decisiones] == ["incluir"] * 3
    assert all("error del clasificador" in d.motivos[-1] for d in decisiones)


def test_sin_dudosas_no_llama(con: sqlite3.Connection) -> None:
    sdk = SdkFalso()
    assert clasificar([], ClienteLlm(con, Llm(), sdk=sdk), Llm()) == []
    assert sdk.llamadas == []
