"""Extracción hecha por un agente (Claude Code) en lugar de la API, con la misma validación.

El reto permite «usar Claude Code o el agente/herramientas que prefieras». Este módulo:
1. `exportar`: vuelca, por licitación incluida, el contexto del XML y las páginas seleccionadas de sus pliegos
   (marcadores `[DOC=PCAP pág=N]`) para que el agente las lea.
2. `importar`: carga los JSON que escribe el agente en `agente/<fecha>/`:
   - `clasificacion.json`: `{"<licitacion_id>": {"relevante", "confianza", "motivo"}}` para las dudosas.
   - `<licitacion_id>.json`: `ExtraccionPliegos` (contrato `specs/contracts/extraccion.schema.json`).
   Cada extracción pasa por el validador de citas y el contraste con el XML, exactamente igual que la de Sonnet:
   lo que no esté literal en el pliego queda «No verificado».
"""

from __future__ import annotations

import json
import logging
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from licitaciones.db import guardar_decision, guardar_extraccion, obtener_decisiones, obtener_licitacion
from licitaciones.extract.llm_extractor import contexto_xml
from licitaciones.extract.pages import componer, seleccionar
from licitaciones.extract.validator import contrastar, validar
from licitaciones.filter.llm_classifier import _resolver
from licitaciones.models import Extraccion, ExtraccionPliegos
from licitaciones.orquestador import Contexto, incluidas_del_dia, paginas_de

log = logging.getLogger(__name__)

MODELO_AGENTE = "claude-code (agente)"
MARCA_SIN_IA = "modo sin IA: dudosa incluida por principio V"
PAGINAS_MAX_AGENTE = 12


def carpeta_agente(ctx: Contexto) -> Path:
    return Path("agente") / ctx.fecha.isoformat()


def exportar(ctx: Contexto, destino: Path) -> dict[str, int]:
    """Un .txt por licitación incluida con su contexto XML y las páginas relevantes de los pliegos."""
    destino.mkdir(parents=True, exist_ok=True)
    cfg = ctx.config.documentos.model_copy(update={"paginas_pliego_corto": 0, "max_paginas_llm": PAGINAS_MAX_AGENTE})
    total: Counter[str] = Counter()
    for lic, decision in incluidas_del_dia(ctx):
        assert lic.id is not None
        paginas = paginas_de(ctx, lic.id)
        dudosa = MARCA_SIN_IA in decision.motivos
        cabecera = f"ID {lic.id} · {'DUDOSA (clasificar) · ' if dudosa else ''}{lic.enlace}\n{contexto_xml(lic)}\n"
        if not paginas:
            texto = cabecera + "\n(Sin pliegos descargados)\n"
            total["sin_paginas"] += 1
        else:
            seleccion = seleccionar(paginas, cfg, mejores=2, vecinas=(0, 1))
            texto = cabecera + f"\nPáginas totales: {len(paginas)} · enviadas: {len(seleccion)}\n\n"
            texto += componer(paginas, seleccion)
            total["exportadas"] += 1
        (destino / f"{lic.id}.txt").write_text(texto, encoding="utf-8")
    return dict(total)


def importar(ctx: Contexto, carpeta: Path) -> dict[str, int]:
    total: Counter[str] = Counter()
    tz = ZoneInfo(ctx.config.zona_horaria)

    clasificacion = carpeta / "clasificacion.json"
    if clasificacion.exists():
        resultados: dict[str, dict[str, object]] = json.loads(clasificacion.read_text(encoding="utf-8"))
        for decision in obtener_decisiones(ctx.con, ctx.fecha):
            r = resultados.get(str(decision.licitacion_id))
            if r is None:
                continue
            base = decision.model_copy(
                update={"estado": "dudoso", "motivos": [m for m in decision.motivos if m != MARCA_SIN_IA]}
            )
            resuelta = _resolver(base, dict(r), ctx.config.llm.umbral_confianza, MODELO_AGENTE)
            guardar_decision(ctx.con, resuelta)
            total[f"dudosas_{resuelta.estado}"] += 1

    for ruta in sorted(carpeta.glob("*.json")):
        if ruta.name == "clasificacion.json":
            continue
        licitacion_id = int(ruta.stem)
        lic = obtener_licitacion(ctx.con, licitacion_id)
        if lic is None:
            ctx.error("agente", f"licitación {licitacion_id} no existe", ruta.name)
            continue
        datos = ExtraccionPliegos.model_validate_json(ruta.read_text(encoding="utf-8"))
        paginas = paginas_de(ctx, licitacion_id)
        validada, no_verificado = validar(datos, paginas, ctx.config.validador)
        guardar_extraccion(
            ctx.con,
            Extraccion(
                licitacion_id=licitacion_id,
                datos=validada,
                modelo=MODELO_AGENTE,
                no_verificado=no_verificado,
                discrepancias=contrastar(validada, lic, ctx.config.validador),
                excluida_por_pliego=not validada.es_ti.valor,
                creado=datetime.now(tz),
            ),
        )
        total["extracciones"] += 1
        if no_verificado:
            total["campos_no_verificados"] += len(no_verificado)
            log.warning("%s: no verificado %s", lic.expediente, ", ".join(no_verificado))
    resultado = dict(total)
    ctx.contar("agente", resultado)
    return resultado
