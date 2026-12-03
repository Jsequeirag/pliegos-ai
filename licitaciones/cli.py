"""CLI del pipeline: argumentos, fecha por defecto y plan de ejecución.

De momento solo construye y muestra el plan; cada etapa se conectará en su tarea.
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from licitaciones.config import RUTA_CONFIG_POR_DEFECTO, Config, cargar_config

log = logging.getLogger("licitaciones")

# Orden fijo de etapas (constitución III): reglas → Haiku → Sonnet → informe → web.
PASOS: tuple[str, ...] = ("ingest", "filtrar", "docs", "extraer", "informe", "web")

DESCRIPCION_PASOS: dict[str, str] = {
    "ingest": "Descargar feeds PLACSP (ATOM/ZIP) y normalizar CODICE → SQLite",
    "filtrar": "Reglas (fecha, anulada, importe, temática) + Haiku para dudosos",
    "docs": "Localizar y descargar PCAP/PPT/anexos; texto por página (OCR si hace falta)",
    "extraer": "Sonnet lee los pliegos (4 bloques) y el validador comprueba las citas",
    "informe": "Generar Excel, Markdown y JSON del día",
    "web": "Copiar resultados a public/data/ y actualizar index.json",
    "informe-runs": "Mostrar tiempos, tokens y coste de las ejecuciones de la fecha",
    "exportar-agente": "Volcar contexto y páginas de los pliegos para que los lea el agente (Claude Code)",
    "importar-agente": "Importar y validar la clasificación y las extracciones escritas por el agente",
}
# Pasos que no forman parte de la ejecución completa (solo con --paso).
PASOS_SUELTOS: tuple[str, ...] = ("informe-runs", "exportar-agente", "importar-agente")

# Pasos que llaman a la API de Claude (se omiten las llamadas con --sin-ia).
PASOS_CON_IA = frozenset({"filtrar", "extraer"})


@dataclass(frozen=True)
class Plan:
    fecha: date
    pasos: tuple[str, ...]
    sin_ia: bool
    forzar: bool
    modo: str


def ayer_madrid(ahora: datetime | None = None, zona: str = "Europe/Madrid") -> date:
    """Día anterior en la zona horaria dada (por defecto, la del pipeline)."""
    tz = ZoneInfo(zona)
    actual = ahora.astimezone(tz) if ahora is not None else datetime.now(tz)
    return actual.date() - timedelta(days=1)


def _fecha(valor: str) -> date:
    try:
        return date.fromisoformat(valor)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"fecha inválida '{valor}', usa AAAA-MM-DD") from exc


def crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pipeline.py",
        description="Licitaciones de web, software e IA de PLACSP: lee pliegos y genera Excel, Markdown, JSON y web.",
    )
    parser.add_argument("--fecha", type=_fecha, help="día de publicación AAAA-MM-DD (por defecto, ayer en Madrid)")
    parser.add_argument(
        "--paso", choices=PASOS + PASOS_SUELTOS, help="ejecutar solo esta etapa (por defecto, todas en orden)"
    )
    parser.add_argument("--sin-ia", action="store_true", help="no llamar a la API de Claude (solo reglas y caché)")
    parser.add_argument("--forzar", action="store_true", help="ignorar la caché de la etapa y rehacerla")
    parser.add_argument("--modo", choices=("feed", "zip", "auto"), help="origen de la ingesta (por defecto, config)")
    parser.add_argument("--config", type=Path, default=RUTA_CONFIG_POR_DEFECTO, help="ruta de config.yaml")
    parser.add_argument(
        "--set",
        dest="overrides",
        action="append",
        default=[],
        metavar="CLAVE=VALOR",
        help="sobrescribir una clave de la config, p. ej. --set filtro.importe_max=50000 (repetible)",
    )
    parser.add_argument("--solo-plan", action="store_true", help="mostrar el plan sin ejecutar nada")
    parser.add_argument("-v", "--verbose", action="store_true", help="log en nivel DEBUG")
    return parser


def construir_plan(args: argparse.Namespace, config: Config, ahora: datetime | None = None) -> Plan:
    fecha: date = args.fecha or ayer_madrid(ahora, config.zona_horaria)
    pasos = (args.paso,) if args.paso else PASOS
    return Plan(fecha=fecha, pasos=pasos, sin_ia=args.sin_ia, forzar=args.forzar, modo=config.ingesta.modo)


def formatear_plan(plan: Plan, config: Config) -> str:
    lineas = [
        f"Plan de ejecución · fecha {plan.fecha.isoformat()} ({config.zona_horaria})",
        f"  modo de ingesta: {plan.modo} · sin IA: {'sí' if plan.sin_ia else 'no'}"
        f" · forzar: {'sí' if plan.forzar else 'no'}",
    ]
    for n, paso in enumerate(plan.pasos, start=1):
        nota = " [sin llamadas a IA]" if plan.sin_ia and paso in PASOS_CON_IA else ""
        lineas.append(f"  {n}. {paso}: {DESCRIPCION_PASOS[paso]}{nota}")
    lineas.append("Supuestos activos:")
    lineas.extend(f"  {clave}: {texto}" for clave, texto in config.supuestos().items())
    return "\n".join(lineas)


def _salida_utf8() -> None:
    """En Windows, la salida redirigida (cron, logs) usa cp1252 y rompe tildes y «→»."""
    for flujo in (sys.stdout, sys.stderr):
        reconfigurar = getattr(flujo, "reconfigure", None)
        if reconfigurar is not None:
            reconfigurar(encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    _salida_utf8()
    parser = crear_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    overrides = list(args.overrides)
    if args.modo:
        overrides.append(f"ingesta.modo={args.modo}")
    try:
        config = cargar_config(args.config, overrides)
    except ValueError as exc:  # incluye ValidationError de pydantic
        parser.error(f"configuración inválida: {exc}")
    plan = construir_plan(args, config)
    print(formatear_plan(plan, config))
    if args.solo_plan:
        return 0
    return ejecutar(plan, config)


def ejecutar(plan: Plan, config: Config) -> int:
    """Ejecuta los pasos del plan en orden. Devuelve 1 si algún paso registró errores."""
    from licitaciones import orquestador  # import diferido: --solo-plan no abre la base de datos

    if plan.pasos == ("informe-runs",):  # solo lectura: no registra una ejecución nueva en `runs`
        from licitaciones.db import conectar
        from licitaciones.report.runs import formatear_runs

        print(formatear_runs(conectar(config.rutas.base_datos), plan.fecha))
        return 0

    ctx = orquestador.Contexto(config, plan.fecha, sin_ia=plan.sin_ia, forzar=plan.forzar)
    try:
        for paso in plan.pasos:
            log.info("Paso %s", paso)
            if paso == "ingest":
                orquestador.paso_ingest(ctx)
            elif paso == "filtrar":
                print(orquestador.formatear_filtro(orquestador.paso_filtrar(ctx), plan.fecha))
            elif paso == "docs":
                print(f"Documentos: {orquestador.paso_docs(ctx)}")
            elif paso == "extraer":
                print(f"Extracción: {orquestador.paso_extraer(ctx)}")
            elif paso == "exportar-agente":
                from licitaciones import agente

                destino = config.rutas.datos / "agente" / plan.fecha.isoformat()
                print(f"Exportado en {destino}: {agente.exportar(ctx, destino)}")
            elif paso == "importar-agente":
                from licitaciones import agente

                print(f"Importado: {agente.importar(ctx, agente.carpeta_agente(ctx))}")
            elif paso == "web":
                from licitaciones.publish.web_data import publicar

                print(f"Web: {publicar(plan.fecha, config.rutas.salida, config.rutas.web_datos)}")
            elif paso == "informe":
                for tipo, ruta in orquestador.paso_informe(ctx).items():
                    print(f"Informe {tipo}: {ruta}")
            else:
                log.warning("Paso %s todavía no implementado: se omite", paso)
    finally:
        run = ctx.cerrar()
    log.info("Run %s terminado: %d errores, coste %.4f €", run.id, len(run.errores), run.coste_eur)
    return 1 if run.errores else 0
