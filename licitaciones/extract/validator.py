"""Validador de citas (constitución II). Esqueleto de T033; se implementa en T034."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from licitaciones.config import Validador
from licitaciones.models import Discrepancia, ExtraccionPliegos, Licitacion

NO_VERIFICADO = "No verificado"
Paginas = Mapping[tuple[str, int], str]


@dataclass(frozen=True)
class Verificacion:
    ok: bool
    pagina: int | None = None
    metodo: str = ""
    puntuacion: float = 0.0


def normalizar(texto: str) -> str:
    raise NotImplementedError("T034")


def verificar_cita(cita: str, documento: str, pagina: int, paginas: Paginas, cfg: Validador) -> Verificacion:
    raise NotImplementedError("T034")


def validar(ext: ExtraccionPliegos, paginas: Paginas, cfg: Validador) -> tuple[ExtraccionPliegos, list[str]]:
    raise NotImplementedError("T034")


def contrastar(ext: ExtraccionPliegos, lic: Licitacion, cfg: Validador) -> list[Discrepancia]:
    raise NotImplementedError("T034")
