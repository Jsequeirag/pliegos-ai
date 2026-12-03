"""Construye el `ResultadoDia` desde la base de datos (fuente única para JSON, Excel, Markdown y web)."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from licitaciones.config import Config
from licitaciones.db import obtener_decisiones, obtener_extraccion, obtener_licitacion
from licitaciones.models import (
    Decision,
    DescarteResultado,
    FichaResultado,
    Licitacion,
    ResultadoDia,
    ResumenResultado,
)
from licitaciones.texto import donde_presentar


def construir(con: sqlite3.Connection, config: Config, fecha: date) -> ResultadoDia:
    fichas: list[FichaResultado] = []
    descartes: list[DescarteResultado] = []
    for decision in obtener_decisiones(con, fecha):
        lic = obtener_licitacion(con, decision.licitacion_id) if decision.licitacion_id is not None else None
        if lic is None or lic.id is None:
            continue
        if decision.estado == "incluir":
            fichas.append(_ficha(con, lic, decision))
        elif decision.estado == "descartar" and decision.senal_ti:
            descartes.append(
                DescarteResultado(
                    id=lic.id,
                    expediente=lic.expediente,
                    organo=lic.organo,
                    titulo=lic.titulo,
                    enlace=lic.enlace,
                    importe_sin_iva=lic.importe_sin_iva,
                    cpv=lic.cpv,
                    motivo_descarte=decision.motivos,
                )
            )

    fichas.sort(key=lambda f: (f.importe_sin_iva is None, f.importe_sin_iva or 0))
    contadores = _contadores(con, fecha)
    coste, haiku, sonnet = _coste(con, fecha)
    menores = [v for k, v in contadores.get("ingest", {}).items() if k.endswith("_ti_del_dia")]
    resumen = ResumenResultado(
        candidatas=contadores.get("filtrar", {}).get("candidatas", len(fichas) + len(descartes)),
        incluidas=sum(1 for f in fichas if not f.excluida_por_pliego),
        con_pliegos_leidos=contar_leidas(fichas),
        descartes_relevantes=len(descartes),
        menores_ti_del_dia=sum(menores) if menores else None,
        campos_no_verificados=sum(len(f.no_verificado) for f in fichas),
        coste_eur=coste,
        tokens_haiku=haiku,
        tokens_sonnet=sonnet,
    )
    return ResultadoDia(
        fecha=fecha,
        generado=datetime.now(ZoneInfo(config.zona_horaria)),
        supuestos=config.supuestos(),
        resumen=resumen,
        licitaciones=fichas,
        descartes=descartes,
    )


def contar_leidas(fichas: list[FichaResultado]) -> int:
    """Licitaciones de la lista con los pliegos leídos (sin contar las excluidas tras leerlos)."""
    return sum(1 for f in fichas if f.extraccion is not None and not f.excluida_por_pliego)


def _ficha(con: sqlite3.Connection, lic: Licitacion, decision: Decision) -> FichaResultado:
    assert lic.id is not None
    ext = obtener_extraccion(con, lic.id)
    return FichaResultado(
        id=lic.id,
        expediente=lic.expediente,
        organo=lic.organo,
        organo_nif=lic.organo_nif,
        titulo=lic.titulo,
        enlace=lic.enlace,
        fuentes=lic.fuentes,
        tipo_contrato=lic.tipo_contrato,
        fecha_publicacion=lic.fecha_anuncio_licitacion,
        fecha_fuente=lic.fecha_fuente,
        importe_sin_iva=lic.importe_sin_iva,
        importe_con_iva=lic.importe_con_iva,
        valor_estimado=lic.valor_estimado,
        importe_fuente=lic.importe_fuente,
        cpv=lic.cpv,
        fin_plazo_xml=lic.fin_plazo_xml,
        donde_presentar_xml=donde_presentar(lic.enlace, lic.presentacion_xml),
        duracion_xml=lic.duracion_xml,
        prorroga_xml=lic.prorroga_xml,
        por_lote=decision.por_lote,
        lotes_incluidos=decision.lotes_incluidos,
        motivo_inclusion=decision.motivos,
        criterios_xml=lic.criterios_xml,
        documentos=lic.documentos,
        extraccion=ext.datos if ext else None,
        modelo_extraccion=ext.modelo if ext else None,
        no_verificado=ext.no_verificado if ext else [],
        discrepancias=ext.discrepancias if ext else [],
        excluida_por_pliego=ext.excluida_por_pliego if ext else False,
    )


def _contadores(con: sqlite3.Connection, fecha: date) -> dict[str, dict[str, int]]:
    """Contadores fusionados de los runs de la fecha (vale el último de cada paso)."""
    fusion: dict[str, dict[str, int]] = {}
    for fila in con.execute("SELECT contadores FROM runs WHERE fecha_objetivo = ? ORDER BY id", (fecha.isoformat(),)):
        fusion.update(json.loads(fila["contadores"]))
    return fusion


def _coste(con: sqlite3.Connection, fecha: date) -> tuple[float, int, int]:
    fila = con.execute(
        "SELECT COALESCE(SUM(coste_eur), 0), COALESCE(SUM(tokens_haiku), 0), COALESCE(SUM(tokens_sonnet), 0)"
        " FROM runs WHERE fecha_objetivo = ?",
        (fecha.isoformat(),),
    ).fetchone()
    return float(fila[0]), int(fila[1]), int(fila[2])


def guardar_json(resultado: ResultadoDia, carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"resultado_{resultado.fecha.isoformat()}.json"
    ruta.write_text(resultado.model_dump_json(indent=2), encoding="utf-8")
    return ruta


def leer_json(ruta: Path) -> ResultadoDia:
    return ResultadoDia.model_validate_json(ruta.read_text(encoding="utf-8"))
