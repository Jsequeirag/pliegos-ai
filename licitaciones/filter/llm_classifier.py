"""Clasificación de dudosas con Claude Haiku (S5). Ante la duda, se incluye (principio V).

Una llamada por lote de `llm.lote_clasificador` licitaciones con salida estructurada
`{resultados: [{id, relevante, confianza, motivo}]}`. La decisión final:
- `relevante=true` → incluir.
- `relevante=false` y `confianza >= umbral` → descartar (conserva `senal_ti`: va a Descartes relevantes).
- `relevante=false` y `confianza < umbral` → incluir.
- Sin IA, error de la API o licitación ausente en la respuesta → incluir, con el motivo anotado.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from licitaciones.config import Llm
from licitaciones.llm.client import ClienteLlm, LlmError
from licitaciones.models import Decision, Licitacion

log = logging.getLogger(__name__)

SYSTEM = """Eres un analista de contratación pública española. Recibes licitaciones dudosas (JSON) y decides, para \
cada una, si está relacionada con desarrollo web, software o inteligencia artificial.

Es relevante si el objeto incluye, aunque sea en parte: desarrollo, mantenimiento o evolución de aplicaciones, \
webs, portales, sedes electrónicas o sistemas de información; licencias, suscripciones o servicios SaaS de software; \
implantación o integración de plataformas; analítica de datos, chatbots o IA.
No es relevante si solo es: suministro de hardware sin software, telecomunicaciones o cableado, obras, \
limpieza, formación genérica, o usos no informáticos de palabras como "plataforma", "aplicación" o "licencia" \
(plataformas elevadoras, aplicación de pintura o fitosanitarios, licencias de uso del dominio público).

Ante la duda, relevante=true. `confianza` va de 0 a 1 y mide lo seguro que estás de tu respuesta. \
`motivo` es una frase breve en español. Devuelve un resultado por cada `id` recibido."""

ESQUEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["resultados"],
    "properties": {
        "resultados": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "relevante", "confianza", "motivo"],
                "properties": {
                    "id": {"type": "integer"},
                    "relevante": {"type": "boolean"},
                    "confianza": {"type": "number"},
                    "motivo": {"type": "string"},
                },
            },
        }
    },
}


def _ficha(indice: int, lic: Licitacion, decision: Decision) -> dict[str, Any]:
    return {
        "id": indice,
        "titulo": lic.titulo,
        "organo": lic.organo,
        "cpv": lic.cpv,
        "lotes": [lt.nombre for lt in lic.lotes if lt.nombre],
        "motivo_regla": decision.motivos[-1] if decision.motivos else "",
    }


def clasificar(dudosas: list[tuple[Licitacion, Decision]], cliente: ClienteLlm, config: Llm) -> list[Decision]:
    """Resuelve cada decisión `dudoso` a `incluir` o `descartar`. Devuelve las decisiones en el mismo orden."""
    resultado: list[Decision] = []
    for inicio in range(0, len(dudosas), config.lote_clasificador):
        lote = dudosas[inicio : inicio + config.lote_clasificador]
        resultado.extend(_clasificar_lote(lote, cliente, config))
    return resultado


def _clasificar_lote(lote: list[tuple[Licitacion, Decision]], cliente: ClienteLlm, config: Llm) -> list[Decision]:
    fichas = [_ficha(i, lic, d) for i, (lic, d) in enumerate(lote)]
    contenido = json.dumps(fichas, ensure_ascii=False, sort_keys=True)
    try:
        respuesta = cliente.llamar(
            modelo=config.modelo_clasificador,
            system=SYSTEM,
            contenido=contenido,
            esquema=ESQUEMA,
            max_tokens=config.max_tokens_clasificador,
            effort=config.effort_clasificador,
        )
    except LlmError as exc:
        log.warning("Clasificador: error de la API (%s); se incluyen las %d dudosas", exc, len(lote))
        return [_incluir(d, f"error del clasificador ({exc}): se incluye por principio V") for _, d in lote]

    if respuesta is None:
        return [_incluir(d, "modo sin IA: dudosa incluida por principio V") for _, d in lote]

    por_id = {r["id"]: r for r in respuesta.datos.get("resultados", []) if isinstance(r, dict) and "id" in r}
    decisiones = []
    for i, (_, decision) in enumerate(lote):
        r = por_id.get(i)
        if r is None:
            decisiones.append(_incluir(decision, "el clasificador no devolvió resultado: se incluye por principio V"))
        else:
            decisiones.append(_resolver(decision, r, config.umbral_confianza, respuesta.modelo))
    return decisiones


def _resolver(decision: Decision, r: dict[str, Any], umbral: float, modelo: str) -> Decision:
    confianza = min(max(float(r.get("confianza", 0.0)), 0.0), 1.0)
    motivo = str(r.get("motivo", "")).strip()
    relevante = bool(r.get("relevante", True))
    if relevante:
        estado, texto = "incluir", f"{modelo}: relevante ({confianza:.2f}) — {motivo}"
    elif confianza >= umbral:
        estado, texto = "descartar", f"{modelo}: no relevante ({confianza:.2f}) — {motivo}"
    else:
        estado, texto = (
            "incluir",
            f"{modelo}: no relevante con confianza baja ({confianza:.2f} < {umbral}): se incluye — {motivo}",
        )
    return decision.model_copy(
        update={
            "estado": estado,
            "motivos": [*decision.motivos, texto],
            "llm_confianza": confianza,
            "llm_motivo": motivo,
        }
    )


def _incluir(decision: Decision, motivo: str) -> Decision:
    return decision.model_copy(update={"estado": "incluir", "motivos": [*decision.motivos, motivo]})
