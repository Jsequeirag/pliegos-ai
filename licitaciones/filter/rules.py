"""Filtro por reglas (fecha → anulada → importe → temática). Esqueleto de T023; se implementa en T024."""

from __future__ import annotations

from datetime import date

from licitaciones.config import Filtro
from licitaciones.models import Decision, Licitacion


def evaluar(lic: Licitacion, fecha: date, filtro: Filtro) -> Decision:
    raise NotImplementedError("T024")
