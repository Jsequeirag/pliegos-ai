"""Excel del día: hojas Resumen, Baremos, Descartes y Supuestos (plan.md §6)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from licitaciones.models import Campo, FichaResultado, ResultadoDia

PENDIENTE = "Pendiente de lectura de pliegos"
COLUMNAS_RESUMEN = [
    "fecha_publicacion", "expediente", "organo", "titulo", "enlace", "importe_sin_iva", "importe_con_iva",
    "valor_estimado", "duracion", "prorrogas", "forma_pago", "que_piden", "formula_precio", "baja_temeraria",
    "cierre_fecha_hora", "donde_presentar", "cpv", "fuente", "motivo_inclusion", "no_verificado", "discrepancias",
]  # fmt: skip
COLUMNAS_BAREMOS = [
    "expediente",
    "lote",
    "criterio",
    "tipo",
    "puntos",
    "como_se_calcula",
    "cita",
    "documento",
    "pagina",
]
COLUMNAS_DESCARTES = ["expediente", "organo", "titulo", "enlace", "importe_sin_iva", "cpv", "motivo_descarte"]
ANCHOS = {"titulo": 60, "que_piden": 60, "formula_precio": 50, "baja_temeraria": 50, "motivo_inclusion": 50,
          "motivo_descarte": 60, "como_se_calcula": 60, "cita": 60, "organo": 40, "enlace": 30}  # fmt: skip
CABECERA = PatternFill("solid", fgColor="1F3A5F")
AMBAR = PatternFill("solid", fgColor="FFE8A3")


def _valor(campo: Campo | None) -> str | None:
    return campo.valor if campo is not None else None


def fila_resumen(f: FichaResultado) -> list[object]:
    ext = f.extraccion
    pliego = ext is not None

    def bloque(campo: Campo | None, respaldo: str | None = None) -> object:
        valor = _valor(campo) if pliego else None
        if valor is not None:
            return valor
        if respaldo is not None:
            return f"{respaldo} (anuncio)"
        return None if pliego else PENDIENTE

    cuanto = ext.cuanto_pagan if ext else None
    return [
        f.fecha_publicacion.isoformat() if f.fecha_publicacion else None,
        f.expediente,
        f.organo,
        f.titulo,
        f.enlace,
        f.importe_sin_iva,
        f.importe_con_iva,
        f.valor_estimado,
        bloque(cuanto.duracion if cuanto else None, f.duracion_xml),
        bloque(cuanto.prorrogas if cuanto else None, f.prorroga_xml),
        bloque(cuanto.forma_pago if cuanto else None),
        ext.que_piden.resumen if ext else PENDIENTE,
        bloque(ext.baremo.formula_precio if ext else None),
        bloque(ext.baremo.baja_temeraria if ext else None),
        bloque(
            ext.cierre.fecha_hora if ext else None,
            f.fin_plazo_xml.strftime("%d/%m/%Y %H:%M") if f.fin_plazo_xml else None,
        ),
        bloque(ext.cierre.donde_presentar if ext else None, f.donde_presentar_xml),
        ", ".join(f.cpv),
        ", ".join(f.fuentes),
        " | ".join(f.motivo_inclusion),
        ", ".join(f.no_verificado),
        " | ".join(f"{d.campo}: XML {d.valor_xml} / pliego {d.valor_pliego}" for d in f.discrepancias),
    ]


def escribir(resultado: ResultadoDia, ruta: Path) -> Path:
    libro = Workbook()
    resumen = libro.active
    assert resumen is not None
    resumen.title = "Resumen"
    _tabla(resumen, COLUMNAS_RESUMEN, [fila_resumen(f) for f in resultado.licitaciones])

    baremos = libro.create_sheet("Baremos")
    filas_baremo: list[list[object]] = []
    for f in resultado.licitaciones:
        if f.extraccion is not None:
            for c in f.extraccion.baremo.criterios:
                filas_baremo.append(
                    [
                        f.expediente,
                        c.lote,
                        c.criterio,
                        c.tipo,
                        c.puntos,
                        c.como_se_calcula,
                        c.cita,
                        c.documento,
                        c.pagina,
                    ]
                )
        else:  # sin pliego: criterios declarados en el XML, marcados como tales
            for cx in f.criterios_xml:
                filas_baremo.append(
                    [f.expediente, cx.lote, cx.descripcion, cx.tipo, cx.puntos, "(XML)", None, None, None]
                )
    _tabla(baremos, COLUMNAS_BAREMOS, filas_baremo)

    descartes = libro.create_sheet("Descartes")
    _tabla(
        descartes,
        COLUMNAS_DESCARTES,
        [
            [
                d.expediente,
                d.organo,
                d.titulo,
                d.enlace,
                d.importe_sin_iva,
                ", ".join(d.cpv),
                " | ".join(d.motivo_descarte),
            ]
            for d in resultado.descartes
        ],
    )

    supuestos = libro.create_sheet("Supuestos")
    r = resultado.resumen
    filas_sup: list[list[object]] = [[k, v] for k, v in resultado.supuestos.items()]
    filas_sup += [
        ["Fecha", resultado.fecha.isoformat()],
        ["Generado", resultado.generado.isoformat(timespec="seconds")],
        ["Candidatas", r.candidatas],
        ["Incluidas", r.incluidas],
        ["Con pliegos leídos", r.con_pliegos_leidos],
        ["Descartes relevantes", r.descartes_relevantes],
        ["Contratos menores de web, software e IA del día (S4)", r.menores_ti_del_dia],
        ["Campos no verificados", r.campos_no_verificados],
        ["Coste IA (€)", round(r.coste_eur, 4)],
    ]
    _tabla(supuestos, ["supuesto", "valor"], filas_sup)

    ruta.parent.mkdir(parents=True, exist_ok=True)
    libro.save(ruta)
    return ruta


def _tabla(hoja: Worksheet, columnas: Sequence[str], filas: Sequence[Sequence[object]]) -> None:
    hoja.append(list(columnas))
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = CABECERA
    for fila in filas:
        hoja.append(list(fila))
    for i, nombre in enumerate(columnas, start=1):
        hoja.column_dimensions[get_column_letter(i)].width = ANCHOS.get(nombre, 18)
    for fila_celdas in hoja.iter_rows(min_row=2):
        for celda in fila_celdas:
            celda.alignment = Alignment(wrap_text=True, vertical="top")
            if celda.value == "No verificado":
                celda.fill = AMBAR
    hoja.freeze_panes = "A2"
    hoja.auto_filter.ref = f"A1:{get_column_letter(len(columnas))}{max(1, len(filas) + 1)}"
