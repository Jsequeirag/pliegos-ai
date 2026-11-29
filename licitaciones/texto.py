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


PLATAFORMAS = {
    "contrataciondelestado.es": "Plataforma de Contratación del Sector Público (PLACSP)",
    "contrataciondelsectorpublico.gob.es": "Plataforma de Contratación del Sector Público (PLACSP)",
    "contractaciopublica.cat": "Plataforma de Serveis de Contractació Pública (Generalitat de Catalunya)",
    "contractaciopublica.gencat.cat": "Plataforma de Serveis de Contractació Pública (Generalitat de Catalunya)",
    "contratos-publicos.comunidad.madrid": "Portal de Contratación Pública de la Comunidad de Madrid",
    "contratosdegalicia.gal": "Plataforma de Contratos Públicos de Galicia",
    "contratacion.euskadi.eus": "Plataforma de Contratación Pública en Euskadi",
    "hacienda.navarra.es": "Portal de Contratación de Navarra",
}
PRESENTACION = {"1": "electrónica", "2": "manual", "3": "manual y electrónica"}


def donde_presentar(enlace: str, presentacion_xml: str | None) -> str | None:
    """Plataforma oficial (por el dominio del enlace) y forma de presentación del XML (SubmissionMethodCode)."""
    plataforma = next((nombre for dominio, nombre in PLATAFORMAS.items() if dominio in enlace), None)
    forma = PRESENTACION.get(presentacion_xml or "")
    if plataforma and forma:
        return f"Presentación {forma} en {plataforma}"
    return plataforma or (f"Presentación {forma}" if forma else None)
