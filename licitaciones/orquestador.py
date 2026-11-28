"""Orquestación de los pasos del pipeline sobre una fecha (ingest → filtrar → …).

Cada paso es idempotente: repetir la fecha no duplica filas (upsert) ni repite descargas o llamadas
al LLM (caché en disco y en `llm_cache`). Los contadores de cada paso se guardan en `runs`.
"""

from __future__ import annotations

import logging
import sqlite3
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from licitaciones.config import Config
from licitaciones.db import conectar, get_candidatas, guardar_decision, guardar_run, upsert_licitacion
from licitaciones.filter.llm_classifier import clasificar
from licitaciones.filter.rules import es_menor_ti_del_dia, evaluar
from licitaciones.ingest.placsp import Descargador, ErrorDescarga, ingerir_fuente
from licitaciones.llm.client import ClienteLlm
from licitaciones.models import Decision, ErrorEtapa, Licitacion, Run
from licitaciones.texto import euros, fecha_es

log = logging.getLogger(__name__)


@dataclass
class Contexto:
    config: Config
    fecha: date
    sin_ia: bool = False
    forzar: bool = False
    con: sqlite3.Connection = field(init=False)
    run: Run = field(init=False)
    _cliente: ClienteLlm | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self.con = conectar(self.config.rutas.base_datos)
        tz = ZoneInfo(self.config.zona_horaria)
        run = Run(fecha_objetivo=self.fecha, inicio=datetime.now(tz))
        self.run = run.model_copy(update={"id": guardar_run(self.con, run)})

    @property
    def cliente(self) -> ClienteLlm:
        if self._cliente is None:
            clave = self.config.anthropic_api_key
            self._cliente = ClienteLlm(
                self.con,
                self.config.llm,
                sin_ia=self.sin_ia,
                api_key=clave.get_secret_value() if clave else None,
            )
        return self._cliente

    def contar(self, paso: str, contadores: dict[str, int]) -> None:
        self.run = self.run.model_copy(update={"contadores": {**self.run.contadores, paso: contadores}})
        guardar_run(self.con, self.run)

    def error(self, etapa: str, mensaje: str, referencia: str | None = None) -> None:
        log.error("[%s] %s (%s)", etapa, mensaje, referencia or "-")
        errores = [*self.run.errores, ErrorEtapa(etapa=etapa, mensaje=mensaje, referencia=referencia)]
        self.run = self.run.model_copy(update={"errores": errores})

    def cerrar(self) -> Run:
        if self._cliente is not None:
            self.run = self._cliente.volcar_en_run(self.run)
        self.run = self.run.model_copy(update={"fin": datetime.now(ZoneInfo(self.config.zona_horaria))})
        guardar_run(self.con, self.run)
        return self.run


# ── Paso ingest (descarga + normalización + upsert) ──────────────────────────


def paso_ingest(ctx: Contexto) -> dict[str, int]:
    cfg = ctx.config
    tz = ZoneInfo(cfg.zona_horaria)
    desde = datetime.combine(ctx.fecha - timedelta(days=cfg.ingesta.margen_dias), datetime.min.time(), tzinfo=tz)
    descargador = Descargador(cfg.ingesta, cfg.rutas.datos / "raw", forzar=ctx.forzar)
    total: Counter[str] = Counter()

    for nombre, fuente in cfg.fuentes.items():
        if not fuente.activa:
            continue
        log.info("Ingesta de %s (modo %s)", nombre, cfg.ingesta.modo)
        try:
            paginas = ingerir_fuente(
                descargador, nombre, fuente, ctx.fecha, cfg.ingesta.modo, cfg.ingesta.margen_dias, cfg.zona_horaria
            )
            for feed in paginas:
                for error in feed.errores:
                    ctx.error("ingest", error, nombre)
                total["entradas_no_leidas"] += len(feed.errores)
                for lic in feed.licitaciones:
                    if fuente.solo_conteo:
                        if es_menor_ti_del_dia(lic, ctx.fecha, cfg.filtro, lic.updated.astimezone(tz).date()):
                            total[f"{nombre}_ti_del_dia"] += 1
                        continue
                    if lic.updated < desde:
                        total["fuera_de_ventana"] += 1
                        continue
                    total[upsert_licitacion(ctx.con, lic, cfg.zona_horaria).accion] += 1
        except ErrorDescarga as exc:
            ctx.error("ingest", str(exc), nombre)
            total["fuentes_con_error"] += 1
    total["peticiones_http"] = descargador.peticiones
    resultado = dict(total)
    ctx.contar("ingest", resultado)
    log.info("Ingesta: %s", resultado)
    return resultado


# ── Paso filtrar (reglas + Haiku para dudosas) ───────────────────────────────


@dataclass
class ResultadoFiltro:
    incluidas: list[tuple[Licitacion, Decision]]
    descartes_relevantes: list[tuple[Licitacion, Decision]]
    contadores: dict[str, int]


def paso_filtrar(ctx: Contexto) -> ResultadoFiltro:
    candidatas = get_candidatas(ctx.con, ctx.fecha)
    pares = [(lic, evaluar(lic, ctx.fecha, ctx.config.filtro)) for lic in candidatas]
    por_estado = Counter(d.estado for _, d in pares)

    dudosas = [(lic, d) for lic, d in pares if d.estado == "dudoso"]
    resueltas = iter(clasificar(dudosas, ctx.cliente, ctx.config.llm))
    finales = [(lic, next(resueltas) if d.estado == "dudoso" else d) for lic, d in pares]
    for _, decision in finales:
        guardar_decision(ctx.con, decision)

    incluidas = [(lic, d) for lic, d in finales if d.estado == "incluir"]
    relevantes = [(lic, d) for lic, d in finales if d.estado == "descartar" and d.senal_ti]
    contadores = {
        "candidatas": len(candidatas),
        "reglas_incluir": por_estado["incluir"],
        "reglas_dudoso": por_estado["dudoso"],
        "reglas_descartar": por_estado["descartar"],
        "incluidas": len(incluidas),
        "descartes_relevantes": len(relevantes),
    }
    ctx.contar("filtrar", contadores)
    return ResultadoFiltro(incluidas, relevantes, contadores)


def formatear_filtro(resultado: ResultadoFiltro, fecha: date) -> str:
    c = resultado.contadores
    lineas = [
        f"Licitaciones TI publicadas el {fecha_es(fecha)}: {c['incluidas']} incluidas "
        f"({c['candidatas']} candidatas; reglas: {c['reglas_incluir']} incluir, {c['reglas_dudoso']} dudosas, "
        f"{c['reglas_descartar']} descartar; {c['descartes_relevantes']} descartes con señal TI)",
    ]
    for lic, d in sorted(resultado.incluidas, key=lambda par: par[0].importe_sin_iva or 0):
        importe = euros(lic.importe_sin_iva) if lic.importe_sin_iva is not None else "sin importe"
        lote = f" [por lote {', '.join(d.lotes_incluidos)}]" if d.por_lote else ""
        lineas.append(f"  • {lic.expediente} · {importe}{lote} · {lic.organo[:60]}")
        lineas.append(f"      {lic.titulo[:110]}")
        lineas.append(f"      motivo: {d.motivos[-1][:150]}")
    if resultado.descartes_relevantes:
        lineas.append("Descartes con señal TI (revisar):")
        for lic, d in resultado.descartes_relevantes:
            motivo = next((m for m in d.motivos if not m.startswith("señal TI")), d.motivos[-1])
            lineas.append(f"  - {lic.expediente} · {lic.titulo[:70]} → {motivo[:110]}")
    return "\n".join(lineas)
