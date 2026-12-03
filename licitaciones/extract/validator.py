"""Validador de citas (constitución II) y contraste con el XML.

Cada dato extraído del pliego lleva `cita` + `documento` + `pagina`. La cita se normaliza y se busca
como subcadena en la página indicada y en sus vecinas (±`margen_paginas`); si no aparece literal, se
admite una coincidencia aproximada (`rapidfuzz.partial_ratio >= umbral_fuzzy`) para cortes de línea u OCR.
Si falla, el valor pasa a "No verificado" (los importes, a `None`) y la ruta del campo se añade a la lista.

Reglas adicionales contra alucinaciones:
- Fórmula de precio y baja temeraria: el **valor** también debe estar en la página (copia literal, no paráfrasis).
- Importes: el número debe aparecer en su propia cita.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from rapidfuzz import fuzz

from licitaciones.config import Validador
from licitaciones.models import Campo, CriterioBaremo, Discrepancia, ExtraccionPliegos, Importe, Licitacion

NO_VERIFICADO = "No verificado"
Paginas = Mapping[tuple[str, int], str]  # (tipo de documento, página) → texto

CAMPOS_LITERALES = frozenset({"baremo.formula_precio", "baremo.baja_temeraria"})
_EQUIVALENCIAS = str.maketrans(
    {
        "–": "-", "—": "-", "−": "-", "‐": "-", "‑": "-",
        "“": '"', "”": '"', "«": '"', "»": '"', "„": '"',
        "‘": "'", "’": "'", "´": "'", "`": "'",
        "×": "x", "·": ".", " ": " ", "­": "",
    }
)  # fmt: skip


@dataclass(frozen=True)
class Verificacion:
    ok: bool
    pagina: int | None = None
    metodo: str = ""  # exacta | fuzzy
    puntuacion: float = 0.0


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes, guiones/comillas unificados, sin guiones de corte de línea y espacios colapsados."""
    texto = texto.translate(_EQUIVALENCIAS)
    texto = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", texto)  # palabra par-\ntida → partida
    texto = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", texto).strip().lower()


def verificar_cita(cita: str, documento: str, pagina: int, paginas: Paginas, cfg: Validador) -> Verificacion:
    objetivo = normalizar(cita)
    if not objetivo:
        return Verificacion(False)
    candidatas = [pagina] + [pagina + d * s for d in range(1, cfg.margen_paginas + 1) for s in (-1, 1)]
    textos = [(n, normalizar(paginas[(documento, n)])) for n in candidatas if (documento, n) in paginas]
    for n, texto in textos:
        if objetivo in texto:
            return Verificacion(True, n, "exacta", 100.0)
    mejor = Verificacion(False)
    for n, texto in textos:
        puntuacion = float(fuzz.partial_ratio(objetivo, texto))
        if puntuacion >= cfg.umbral_fuzzy and puntuacion > mejor.puntuacion:
            mejor = Verificacion(True, n, "fuzzy", puntuacion)
    return mejor


# ── Validación de una extracción completa ────────────────────────────────────


def validar(ext: ExtraccionPliegos, paginas: Paginas, cfg: Validador) -> tuple[ExtraccionPliegos, list[str]]:
    """Devuelve la extracción con los campos fallidos marcados y la lista de rutas no verificadas."""
    datos = ext.model_copy(deep=True)
    no_verificado: list[str] = []

    campos: list[tuple[str, Campo]] = [
        ("que_piden.objeto", datos.que_piden.objeto),
        ("cuanto_pagan.duracion", datos.cuanto_pagan.duracion),
        ("cuanto_pagan.prorrogas", datos.cuanto_pagan.prorrogas),
        ("cuanto_pagan.forma_pago", datos.cuanto_pagan.forma_pago),
        ("baremo.formula_precio", datos.baremo.formula_precio),
        ("baremo.baja_temeraria", datos.baremo.baja_temeraria),
        ("cierre.fecha_hora", datos.cierre.fecha_hora),
        ("cierre.donde_presentar", datos.cierre.donde_presentar),
    ]
    for ruta, c in campos:
        if c.valor is not None and not _campo_ok(ruta, c, paginas, cfg):
            c.valor = NO_VERIFICADO
            no_verificado.append(ruta)

    importes: list[tuple[str, Importe]] = [
        ("cuanto_pagan.importe_sin_iva", datos.cuanto_pagan.importe_sin_iva),
        ("cuanto_pagan.importe_con_iva", datos.cuanto_pagan.importe_con_iva),
        ("cuanto_pagan.valor_estimado", datos.cuanto_pagan.valor_estimado),
    ]
    for ruta, imp in importes:
        if imp.valor is not None and not _importe_ok(imp, paginas, cfg):
            imp.valor = None
            no_verificado.append(ruta)

    for i, criterio in enumerate(datos.baremo.criterios):
        if not _criterio_ok(criterio, paginas, cfg):
            criterio.como_se_calcula = NO_VERIFICADO
            no_verificado.append(f"baremo.criterios[{i}]")

    return datos, no_verificado


def _cita_ok(cita: str | None, documento: str | None, pagina: int | None, paginas: Paginas, cfg: Validador) -> bool:
    if not cita or not documento or pagina is None:
        return False
    return verificar_cita(cita, documento, pagina, paginas, cfg).ok


def _campo_ok(ruta: str, c: Campo, paginas: Paginas, cfg: Validador) -> bool:
    if not _cita_ok(c.cita, c.documento, c.pagina, paginas, cfg):
        return False
    if ruta in CAMPOS_LITERALES:
        assert c.valor is not None and c.documento is not None and c.pagina is not None
        return verificar_cita(c.valor, c.documento, c.pagina, paginas, cfg).ok
    return True


def _importe_ok(imp: Importe, paginas: Paginas, cfg: Validador) -> bool:
    if imp.valor is None or not _cita_ok(imp.cita, imp.documento, imp.pagina, paginas, cfg):
        return False
    assert imp.cita is not None
    return _numero_en_texto(imp.valor, imp.cita)


def _criterio_ok(criterio: CriterioBaremo, paginas: Paginas, cfg: Validador) -> bool:
    return _cita_ok(criterio.cita, criterio.documento, criterio.pagina, paginas, cfg)


def _numero_en_texto(valor: float, texto: str) -> bool:
    """¿Aparece `valor` en el texto en formato español o internacional?

    7099.19 → 7.099,19 / 7099,19 / 7099.19 / 7,099.19 (miles con coma, que usan algunos pliegos autonómicos).
    """
    # Espacios colapsados, no eliminados: en una tabla «14.235,80 2.989,52» son dos cifras, no una
    compacto = re.sub(r"\s+", " ", texto)
    entero, decimales = f"{valor:.2f}".split(".")
    miles_coma = f"{int(entero):,}"
    con_miles = miles_coma.replace(",", ".")
    variantes = {
        f"{con_miles},{decimales}",
        f"{entero},{decimales}",
        f"{entero}.{decimales}",
        f"{miles_coma}.{decimales}",
    }
    if decimales == "00":
        variantes |= {con_miles, entero}
    patron = r"(?<![\d.,])(" + "|".join(re.escape(v) for v in sorted(variantes, key=len, reverse=True)) + r")(?![\d])"
    return re.search(patron, compacto) is not None


# ── Contraste con el XML ─────────────────────────────────────────────────────


def contrastar(ext: ExtraccionPliegos, lic: Licitacion, cfg: Validador) -> list[Discrepancia]:
    """Diferencias entre el pliego (ya validado) y el XML: importes (> tolerancia) y fecha/hora de cierre."""
    discrepancias: list[Discrepancia] = []
    pares = [
        ("importe_sin_iva", lic.importe_sin_iva, ext.cuanto_pagan.importe_sin_iva.valor),
        ("importe_con_iva", lic.importe_con_iva, ext.cuanto_pagan.importe_con_iva.valor),
        ("valor_estimado", lic.valor_estimado, ext.cuanto_pagan.valor_estimado.valor),
    ]
    for campo, xml, pliego in pares:
        if xml is not None and pliego is not None and abs(xml - pliego) > cfg.tolerancia_importe_eur:
            discrepancias.append(Discrepancia(campo=campo, valor_xml=_num(xml), valor_pliego=_num(pliego)))

    cierre = ext.cierre.fecha_hora.valor
    if lic.fin_plazo_xml is not None and cierre and cierre != NO_VERIFICADO:
        fecha_pliego = _fecha_hora(cierre)
        if fecha_pliego is not None:
            xml_local = lic.fin_plazo_xml.replace(tzinfo=None, second=0, microsecond=0)
            mismo = fecha_pliego.date() == xml_local.date() and (
                fecha_pliego.time() == datetime.min.time() or fecha_pliego.time() == xml_local.time()
            )
            if not mismo:
                discrepancias.append(
                    Discrepancia(campo="cierre", valor_xml=xml_local.strftime("%d/%m/%Y %H:%M"), valor_pliego=cierre)
                )
    return discrepancias


def _num(valor: float) -> str:
    return f"{valor:.2f}".rstrip("0").rstrip(".")


def _fecha_hora(texto: str) -> datetime | None:
    """Primera fecha dd/mm/aaaa del texto y, si la hay, la hora hh:mm (detrás o delante de la fecha, nunca dentro)."""
    fecha = re.search(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", texto)
    if fecha is None:
        return None
    patron_hora = r"(?<![\d.,/])([01]?\d|2[0-3])[:.h]([0-5]\d)(?![\d.,/])"
    hora = re.search(patron_hora, texto[fecha.end() :]) or re.search(patron_hora, texto[: fecha.start()])
    try:
        return datetime(
            int(fecha.group(3)),
            int(fecha.group(2)),
            int(fecha.group(1)),
            int(hora.group(1)) if hora else 0,
            int(hora.group(2)) if hora else 0,
        )
    except ValueError:
        return None
