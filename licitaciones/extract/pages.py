"""Selección de páginas por bloque antes de llamar a Sonnet (plan.md §5).

Cada bloque tiene expresiones regulares; se puntúan las páginas, se toman las mejores por bloque y sus
vecinas, hasta un máximo de `max_paginas_llm`. Si los documentos son cortos (< `paginas_pliego_corto`
páginas en total), se mandan enteros.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from licitaciones.config import Documentos
from licitaciones.texto import normalizar

BLOQUES: dict[str, list[str]] = {
    "cuanto_pagan": [r"presupuesto base", r"\biva\b", r"valor estimado", r"forma de pago", r"abono", r"factura",
                     r"duracion", r"prorroga"],
    "baremo": [r"criterios de adjudicaci", r"puntuaci", r"ponderaci", r"formula", r"puntos"],
    "baja_temeraria": [r"anormal", r"temerari", r"desproporcionad", r"art(i|í)culo 149"],
    "cierre": [r"plazo de presentaci", r"fecha l(i|í)mite", r"presentaci(o|ó)n de (las )?(ofertas|proposiciones)"],
    "que_piden": [r"\bobjeto\b", r"prestaciones", r"alcance", r"entregables"],
}  # fmt: skip
MEJORES_POR_BLOQUE = 3

Clave = tuple[str, int]  # (tipo de documento, página)


def seleccionar(
    paginas: Mapping[Clave, str],
    cfg: Documentos,
    mejores: int = MEJORES_POR_BLOQUE,
    vecinas: tuple[int, ...] = (-1, 0, 1),
) -> list[Clave]:
    """Páginas a enviar, en orden de documento y página (las `mejores` por bloque y sus `vecinas`)."""
    if len(paginas) < cfg.paginas_pliego_corto:
        return sorted(paginas, key=_orden)

    normalizadas = {clave: normalizar(texto) for clave, texto in paginas.items()}
    elegidas: set[Clave] = set()
    for patrones in BLOQUES.values():
        compilados = [re.compile(p) for p in patrones]
        puntuadas = sorted(
            ((sum(len(c.findall(t)) for c in compilados), clave) for clave, t in normalizadas.items()),
            key=lambda par: (-par[0], _orden(par[1])),
        )
        for puntos, clave in puntuadas[:mejores]:
            if puntos == 0:
                break
            tipo, numero = clave
            elegidas |= {(tipo, numero + d) for d in vecinas if (tipo, numero + d) in paginas}
    seleccion = sorted(elegidas, key=_orden)
    return seleccion[: cfg.max_paginas_llm]


def _orden(clave: Clave) -> tuple[int, str, int]:
    prioridad = {"PCAP": 0, "PPT": 1, "ANEXO": 2, "OTRO": 3}
    return prioridad.get(clave[0], 9), clave[0], clave[1]


def componer(paginas: Mapping[Clave, str], seleccion: list[Clave]) -> str:
    """Texto para el LLM con marcadores `[DOC=PCAP pág=12]` que luego se citan."""
    return "\n\n".join(f"[DOC={tipo} pág={numero}]\n{paginas[(tipo, numero)].strip()}" for tipo, numero in seleccion)
