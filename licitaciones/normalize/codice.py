"""Parser CODICE (ATOM de PLACSP) → modelos `Licitacion`. Esqueleto de T021; se implementa en T022."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from licitaciones.models import Licitacion


class FeedInvalido(ValueError):
    """La página del feed no es XML completo (p. ej. descarga truncada)."""


@dataclass(frozen=True)
class EntradaEliminada:
    """`at:deleted-entry`: una entrada retirada del feed."""

    id_entry: str
    cuando: datetime
    motivo: str | None = None


@dataclass
class FeedParseado:
    licitaciones: list[Licitacion] = field(default_factory=list)
    eliminadas: list[EntradaEliminada] = field(default_factory=list)
    siguiente: str | None = None


def normalizar_expediente(expediente: str) -> str:
    raise NotImplementedError("T022")


def parsear_feed(contenido: bytes, fuente: str, zona: str = "Europe/Madrid") -> FeedParseado:
    raise NotImplementedError("T022")
