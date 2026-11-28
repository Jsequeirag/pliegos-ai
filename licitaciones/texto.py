"""Utilidades de texto compartidas (normalización y formato en español)."""

from __future__ import annotations

import re
import unicodedata
from datetime import date


def sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y con espacios colapsados (para comparar palabras clave)."""
    return re.sub(r"\s+", " ", sin_tildes(texto)).strip().lower()


def euros(valor: float) -> str:
    """4889.25 → '4.889,25 €'."""
    return f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".") + " €"


def fecha_es(valor: date) -> str:
    return valor.strftime("%d/%m/%Y")
