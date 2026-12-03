"""Informe Markdown del día con plantilla jinja2 (`templates/informe.md.j2`)."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from licitaciones.models import FichaResultado, ResultadoDia
from licitaciones.report import bloques
from licitaciones.texto import euros

PLANTILLAS = Path(__file__).resolve().parents[2] / "templates"


def _euros(valor: float | None) -> str:
    return euros(valor) if valor is not None else "—"


def _cierre(f: FichaResultado) -> str:
    return f.fin_plazo_xml.strftime("%d/%m/%Y %H:%M") if f.fin_plazo_xml else "—"


def renderizar(resultado: ResultadoDia) -> str:
    entorno = Environment(
        loader=FileSystemLoader(PLANTILLAS),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        autoescape=False,
    )
    plantilla = entorno.get_template("informe.md.j2")
    return plantilla.render(
        resultado=resultado,
        r=resultado.resumen,
        fecha=resultado.fecha.strftime("%d/%m/%Y"),
        generado=resultado.generado.strftime("%d/%m/%Y %H:%M"),
        euros=_euros,
        cierre=_cierre,
        bloques=bloques,
    )


def escribir(resultado: ResultadoDia, ruta: Path) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(renderizar(resultado), encoding="utf-8")
    return ruta
