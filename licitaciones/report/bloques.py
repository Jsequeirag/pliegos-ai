"""Datos de los 4 bloques para Excel y Markdown: el del pliego y, si falta, el del anuncio (XML)."""

from __future__ import annotations

import re
from typing import Literal

from licitaciones.models import FichaResultado

FORMULA_EN_BAREMO = "La fórmula no es texto en el PDF: ver «cómo se calcula» en el baremo"
_FECHA = re.compile(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{4}")
_NO_VERIFICADO = "No verificado"

CampoImporte = Literal["importe_sin_iva", "importe_con_iva", "valor_estimado"]


def importe(f: FichaResultado, campo: CampoImporte) -> float | None:
    """Importe verificado del pliego; si no consta, el del anuncio. Las diferencias van en `discrepancias`."""
    del_pliego = getattr(f.extraccion.cuanto_pagan, campo).valor if f.extraccion else None
    valor: float | None = del_pliego if del_pliego is not None else getattr(f, campo)
    return valor


def cierre(f: FichaResultado) -> str | None:
    """Fecha y hora exactas. Si el pliego solo da un plazo («15 días desde…»), se antepone la fecha del anuncio."""
    anuncio = f"{f.fin_plazo_xml.strftime('%d/%m/%Y %H:%M')} (anuncio)" if f.fin_plazo_xml else None
    pliego = f.extraccion.cierre.fecha_hora.valor if f.extraccion else None
    if pliego is None:
        return anuncio
    if anuncio is None or pliego == _NO_VERIFICADO or _FECHA.search(pliego):
        return pliego
    return f"{anuncio} · pliego: {pliego}"


def formula_precio(f: FichaResultado) -> str | None:
    """Fórmula literal; si el pliego la trae como imagen, aviso de que está en el baremo."""
    if f.extraccion is None:
        return None
    baremo = f.extraccion.baremo
    if baremo.formula_precio.valor is None and any(c.tipo == "automatico" for c in baremo.criterios):
        return FORMULA_EN_BAREMO
    return baremo.formula_precio.valor
