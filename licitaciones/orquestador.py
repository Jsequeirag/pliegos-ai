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
from licitaciones.db import (
    clave_organo,
    conectar,
    get_candidatas,
    guardar_decision,
    guardar_extraccion,
    guardar_run,
    obtener_decisiones,
    obtener_licitacion,
    upsert_licitacion,
)
from licitaciones.documents.extract_text import (
    DescargadorDocumentos,
    DocumentoNoDescargable,
    guardar_documento,
    obtener_paginas,
)
from licitaciones.documents.locate import (
    documentos_a_leer,
    documentos_en_ficha,
    documentos_manuales,
    necesita_ficha,
)
from licitaciones.extract.llm_extractor import extraer
from licitaciones.extract.pages import Clave, seleccionar
from licitaciones.extract.validator import contrastar, validar
from licitaciones.filter.llm_classifier import clasificar
from licitaciones.filter.rules import es_menor_ti_del_dia, evaluar
from licitaciones.ingest.placsp import Descargador, ErrorDescarga, ingerir_fuente
from licitaciones.llm.client import ClienteLlm, LlmError
from licitaciones.models import Decision, Documento, ErrorEtapa, Extraccion, Licitacion, RefDocumento, Run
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
            if self.config.llm.proveedor == "openrouter":
                clave = self.config.openrouter_api_key
            else:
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
    # El ZIP y el feed traen varias versiones de la misma licitación: cada una cuenta una vez
    menores_contados: set[tuple[str, str, str]] = set()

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
                        clave = (nombre, lic.expediente_norm, clave_organo(lic))
                        if clave not in menores_contados and es_menor_ti_del_dia(
                            lic, ctx.fecha, cfg.filtro, lic.updated.astimezone(tz).date()
                        ):
                            menores_contados.add(clave)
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
        f"Licitaciones de web, software e IA publicadas el {fecha_es(fecha)}: {c['incluidas']} incluidas "
        f"({c['candidatas']} candidatas; reglas: {c['reglas_incluir']} incluir, {c['reglas_dudoso']} dudosas, "
        f"{c['reglas_descartar']} descartar; {c['descartes_relevantes']} descartes con señal de web, software o IA)",
    ]
    for lic, d in sorted(resultado.incluidas, key=lambda par: par[0].importe_sin_iva or 0):
        importe = euros(lic.importe_sin_iva) if lic.importe_sin_iva is not None else "sin importe"
        lote = f" [por lote {', '.join(d.lotes_incluidos)}]" if d.por_lote else ""
        lineas.append(f"  • {lic.expediente} · {importe}{lote} · {lic.organo[:60]}")
        lineas.append(f"      {lic.titulo[:110]}")
        lineas.append(f"      motivo: {d.motivos[-1][:150]}")
    if resultado.descartes_relevantes:
        lineas.append("Descartes con señal de web, software o IA (revisar):")
        for lic, d in resultado.descartes_relevantes:
            motivo = next((m for m in d.motivos if not m.startswith("señal de web, software o IA")), d.motivos[-1])
            lineas.append(f"  - {lic.expediente} · {lic.titulo[:70]} → {motivo[:110]}")
    return "\n".join(lineas)


# ── Pasos docs y extraer (HU2) ───────────────────────────────────────────────


def incluidas_del_dia(ctx: Contexto) -> list[tuple[Licitacion, Decision]]:
    pares = []
    for decision in obtener_decisiones(ctx.con, ctx.fecha):
        if decision.estado == "incluir" and decision.licitacion_id is not None:
            lic = obtener_licitacion(ctx.con, decision.licitacion_id)
            if lic is not None:
                pares.append((lic, decision))
    return pares


def _descargador_docs(ctx: Contexto) -> DescargadorDocumentos:
    cfg = ctx.config
    return DescargadorDocumentos(
        cfg.rutas.datos / "docs",
        user_agent=cfg.ingesta.user_agent,
        timeout_s=cfg.ingesta.timeout_s,
        intervalo_s=1.0 / cfg.ingesta.peticiones_por_segundo,
    )


def _refs(ctx: Contexto, lic: Licitacion, descargador: DescargadorDocumentos) -> list[RefDocumento]:
    manuales = documentos_manuales(lic, ctx.config.rutas.manual)
    if manuales:
        log.info("Usando %d pliegos descargados a mano para %s", len(manuales), lic.expediente)
        return manuales
    refs = documentos_a_leer(lic)
    if refs or not necesita_ficha(lic) or not ctx.config.documentos.fallback_ficha:
        return refs
    ficha = RefDocumento(tipo="OTRO", nombre="ficha oficial", url=lic.enlace)
    ruta, _ = descargador.descargar(ficha, lic.expediente_norm)
    if ruta.suffix != ".html":
        return []
    return documentos_en_ficha(ruta.read_bytes(), lic.enlace)


def paso_docs(ctx: Contexto) -> dict[str, int]:
    """Descarga y extrae el texto por página de los pliegos de cada incluida. Un fallo no para el lote."""
    total: Counter[str] = Counter()
    descargador = _descargador_docs(ctx)
    for lic, _ in incluidas_del_dia(ctx):
        try:
            refs = _refs(ctx, lic, descargador)
        except DocumentoNoDescargable as exc:
            ctx.error("docs", f"ficha oficial: {exc}", lic.expediente)
            refs = []
        if not refs:
            total["sin_documentos"] += 1
        for ref in refs:
            doc = Documento(licitacion_id=lic.id, tipo=ref.tipo, nombre=ref.nombre, url=ref.url)
            ruta = None
            try:
                ruta, sha1 = descargador.descargar(ref, lic.expediente_norm)
                doc = doc.model_copy(update={"ruta_local": ruta, "sha1": sha1, "mime": ruta.suffix.lstrip(".")})
                doc_id = guardar_documento(ctx.con, doc)
                paginas = obtener_paginas(ctx.con, doc_id, ruta, ctx.config.documentos)
                guardar_documento(ctx.con, doc.model_copy(update={"paginas": len(paginas)}))
                total["documentos_ok"] += 1
                ocr = sum(1 for p in paginas if p.metodo == "ocr")
                if ocr:
                    total["paginas_ocr"] += ocr
            except Exception as exc:
                en_cache = ruta is not None and ruta.resolve().is_relative_to(descargador.dir_docs.resolve())
                if en_cache and ruta is not None and not isinstance(exc, DocumentoNoDescargable):
                    # descarga incompleta o corrupta: no se queda en caché (nunca se borra un pliego manual)
                    ruta.unlink(missing_ok=True)
                guardar_documento(ctx.con, doc.model_copy(update={"estado": "error", "error": str(exc)[:500]}))
                ctx.error("docs", f"{ref.nombre}: {exc}", lic.expediente)
                total["documentos_error"] += 1
    resultado = dict(total)
    ctx.contar("docs", resultado)
    return resultado


def paginas_de(ctx: Contexto, licitacion_id: int) -> dict[Clave, str]:
    """Texto por (tipo, página). Un documento por tipo (el primero en prioridad); el resto como OTRO."""
    filas = ctx.con.execute(
        "SELECT id, tipo FROM documentos WHERE licitacion_id = ? AND estado = 'ok' ORDER BY id", (licitacion_id,)
    ).fetchall()
    paginas: dict[Clave, str] = {}
    usados: set[str] = set()
    for fila in filas:
        tipo = fila["tipo"] if fila["tipo"] not in usados else "OTRO"
        if tipo in usados:
            continue
        usados.add(tipo)
        for p in ctx.con.execute("SELECT pagina, texto FROM doc_paginas WHERE documento_id = ?", (fila["id"],)):
            paginas[(tipo, p["pagina"])] = p["texto"]
    return paginas


def paso_extraer(ctx: Contexto) -> dict[str, int]:
    """Sonnet lee los pliegos, el validador comprueba cada cita y se contrasta con el XML."""
    total: Counter[str] = Counter()
    tz = ZoneInfo(ctx.config.zona_horaria)
    for lic, _ in incluidas_del_dia(ctx):
        assert lic.id is not None
        paginas = paginas_de(ctx, lic.id)
        if not paginas:
            total["sin_paginas"] += 1
            continue
        seleccion = seleccionar(paginas, ctx.config.documentos)
        try:
            resultado = extraer(lic, paginas, seleccion, ctx.cliente, ctx.config.llm)
        except LlmError as exc:
            ctx.error("extraer", str(exc), lic.expediente)
            total["errores_llm"] += 1
            continue
        if resultado is None:
            total["omitidas_sin_ia"] += 1
            continue
        datos, respuesta = resultado
        validada, no_verificado = validar(datos, paginas, ctx.config.validador)
        extraccion = Extraccion(
            licitacion_id=lic.id,
            datos=validada,
            modelo=respuesta.modelo,
            tokens_in=respuesta.tokens_in,
            tokens_out=respuesta.tokens_out,
            coste_eur=respuesta.coste_eur,
            no_verificado=no_verificado,
            discrepancias=contrastar(validada, lic, ctx.config.validador),
            excluida_por_pliego=not validada.es_ti.valor,
            creado=datetime.now(tz),
        )
        guardar_extraccion(ctx.con, extraccion)
        total["extraidas"] += 1
        if no_verificado:
            total["campos_no_verificados"] += len(no_verificado)
        if extraccion.excluida_por_pliego:
            total["excluidas_por_pliego"] += 1
    resultado_pasos = dict(total)
    ctx.contar("extraer", resultado_pasos)
    return resultado_pasos


# ── Paso informe (HU3) ───────────────────────────────────────────────────────


def paso_informe(ctx: Contexto) -> dict[str, str]:
    """JSON + Excel + Markdown del día en `rutas.salida`."""
    from licitaciones.report import excel, markdown
    from licitaciones.report.resultado import construir, guardar_json

    resultado = construir(ctx.con, ctx.config, ctx.fecha)
    salida = ctx.config.rutas.salida
    dia = ctx.fecha.isoformat()
    rutas = {
        "json": str(guardar_json(resultado, salida)),
        "excel": str(excel.escribir(resultado, salida / f"resultado_{dia}.xlsx")),
        "markdown": str(markdown.escribir(resultado, salida / f"informe_{dia}.md")),
    }
    ctx.contar("informe", {"incluidas": resultado.resumen.incluidas, "descartes": len(resultado.descartes)})
    return rutas
