"""Filtro por reglas: fecha → anulada → tipo → importe → temática (constitución III).

Devuelve una `Decision` con estado `incluir | descartar | dudoso` y los motivos en español.
`senal_ti` marca cualquier indicio de la temática (CPV 72/48 o de hardware, o palabra clave no anulada por una
negativa): si la licitación se descarta, va a "Descartes relevantes" (principio V).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache

from licitaciones.config import Filtro
from licitaciones.models import Decision, Licitacion, Lote
from licitaciones.normalize.codice import AVISO_LICITACION, AVISOS_POSTERIORES, PREFIJO_ANUNCIO_PREVIO
from licitaciones.texto import euros, fecha_es, normalizar

AVISOS_ANULACION = frozenset({"ANUL_CN", "DESISTIMIENTO"})
ESTADO_ANULADA = "ANUL"


class _Descarte(Exception):
    def __init__(self, motivo: str, relevante: bool = True) -> None:
        super().__init__(motivo)
        self.motivo = motivo
        self.relevante = relevante  # False: no se publicó como licitación ese día → no va a Descartes relevantes


@dataclass
class _Tematica:
    cpv_ti: list[str] = field(default_factory=list)
    cpv_hardware: list[str] = field(default_factory=list)
    cpv_ambiguos: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)  # "idioma: palabra"
    negativas: list[str] = field(default_factory=list)

    @property
    def senal_ti(self) -> bool:
        return bool(self.cpv_ti or self.cpv_hardware or (self.keywords and not self.negativas))

    def resumen(self) -> str:
        partes = []
        if self.cpv_ti:
            partes.append(f"CPV {', '.join(self.cpv_ti)}")
        if self.cpv_hardware:
            partes.append(f"CPV de hardware {', '.join(self.cpv_hardware)}")
        if self.keywords and not self.negativas:
            partes.append(f"palabras clave {', '.join(self.keywords)}")
        return "; ".join(partes)


def evaluar(lic: Licitacion, fecha: date, filtro: Filtro) -> Decision:
    tematica = _analizar_tematica(lic, filtro)
    motivos: list[str] = []
    por_lote = False
    lotes_incluidos: list[str] = []
    try:
        motivos.append(_comprobar_fecha(lic, fecha, filtro))
        _comprobar_anulada(lic, filtro)
        _comprobar_tipo(lic, filtro)
        motivo_importe, lotes_incluidos = _comprobar_importe(lic, filtro)
        motivos.append(motivo_importe)
        por_lote = bool(lotes_incluidos)
    except _Descarte as descarte:
        motivos.append(descarte.motivo)
        if tematica.senal_ti and descarte.relevante:
            motivos.append(f"señal de web, software o IA: {tematica.resumen()}")
        senal = tematica.senal_ti and descarte.relevante
        return _decision(lic, fecha, "descartar", motivos, tematica, senal_ti=senal)

    estado, motivo_tematica = _decidir_tematica(tematica)
    motivos.append(motivo_tematica)
    return _decision(lic, fecha, estado, motivos, tematica, por_lote, lotes_incluidos)


def _decision(
    lic: Licitacion,
    fecha: date,
    estado: str,
    motivos: list[str],
    tematica: _Tematica,
    por_lote: bool = False,
    lotes_incluidos: list[str] | None = None,
    senal_ti: bool | None = None,
) -> Decision:
    return Decision.model_validate(
        {
            "licitacion_id": lic.id,
            "fecha_objetivo": fecha,
            "estado": estado,
            "motivos": motivos,
            "por_lote": por_lote,
            "lotes_incluidos": lotes_incluidos or [],
            "senal_ti": tematica.senal_ti if senal_ti is None else senal_ti,
        }
    )


# ── Fecha (S1) ───────────────────────────────────────────────────────────────


def _comprobar_fecha(lic: Licitacion, fecha: date, filtro: Filtro) -> str:
    if lic.fecha_anuncio_licitacion == fecha:
        if lic.fecha_fuente == "aproximada":
            if filtro.fecha_tipo == "solo_doc_cn":
                raise _Descarte("fecha aproximada (sin anuncio DOC_CN) y el filtro exige DOC_CN")
            return f"fecha aproximada {fecha_es(fecha)} (sin anuncio DOC_CN): revisar"
        return f"anuncio de licitación (DOC_CN) del {fecha_es(fecha)}"

    del_dia = {p.tipo for p in lic.publicaciones if p.fecha == fecha}
    if AVISO_LICITACION in del_dia and lic.fecha_anuncio_licitacion is not None:
        raise _Descarte(
            f"el {fecha_es(fecha)} solo hay una rectificación; el anuncio de licitación es del "
            f"{fecha_es(lic.fecha_anuncio_licitacion)}"
        )
    if del_dia and all(t.startswith(PREFIJO_ANUNCIO_PREVIO) for t in del_dia):
        raise _Descarte(f"el {fecha_es(fecha)} solo hay anuncio previo ({', '.join(sorted(del_dia))})")
    if del_dia & (AVISOS_POSTERIORES | AVISOS_ANULACION):
        raise _Descarte(
            f"el {fecha_es(fecha)} solo hay avisos posteriores a la licitación ({', '.join(sorted(del_dia))})",
            relevante=False,
        )
    if lic.fecha_anuncio_licitacion is None:
        raise _Descarte("sin fecha de anuncio de licitación", relevante=False)
    raise _Descarte(
        f"fecha de anuncio {fecha_es(lic.fecha_anuncio_licitacion)} distinta del {fecha_es(fecha)}", relevante=False
    )


# ── Anulada (S6) y tipo (S9) ─────────────────────────────────────────────────


def _comprobar_anulada(lic: Licitacion, filtro: Filtro) -> None:
    if not filtro.excluir_anuladas:
        return
    if lic.estado == ESTADO_ANULADA or any(p.tipo in AVISOS_ANULACION for p in lic.publicaciones):
        raise _Descarte("licitación anulada o desistida")


def _comprobar_tipo(lic: Licitacion, filtro: Filtro) -> None:
    if filtro.tipos_contrato and lic.tipo_contrato not in filtro.tipos_contrato:
        raise _Descarte(f"tipo de contrato {lic.tipo_contrato} fuera de {', '.join(filtro.tipos_contrato)}")


# ── Importe (S2, S3, S11) ────────────────────────────────────────────────────


def _comprobar_importe(lic: Licitacion, filtro: Filtro) -> tuple[str, list[str]]:
    maximo = filtro.importe_max
    candidatos = [(lic.importe_sin_iva, "presupuesto base sin IVA"), (lic.valor_estimado, "valor estimado")]
    if filtro.campo_importe == "valor_estimado":
        candidatos.reverse()
    importe, campo = next(((v, c) for v, c in candidatos if v is not None), (None, ""))

    if importe is None:
        return "sin importe en el XML: se incluye para revisar", []
    aviso = "" if campo == candidatos[0][1] else f" (sin {candidatos[0][1]} en el XML)"
    if importe < maximo:
        return f"{campo} {euros(importe)} < {euros(maximo)}{aviso}", []

    if filtro.permitir_lotes and lic.lotes:
        lotes = [lt for lt in lic.lotes if lt.importe_sin_iva is not None and lt.importe_sin_iva < maximo]
        lotes_ti = [lt for lt in lotes if _lote_es_ti(lt, filtro)]
        if lotes_ti:
            detalle = ", ".join(f"lote {lt.lote_id} ({euros(lt.importe_sin_iva or 0)})" for lt in lotes_ti)
            return f"total {euros(importe)} ≥ {euros(maximo)}, pero entra por lote: {detalle}", [
                lt.lote_id for lt in lotes_ti
            ]

    motivo = f"importe: {campo} {euros(importe)} ≥ {euros(maximo)}"
    if lic.valor_estimado is not None and lic.valor_estimado < maximo and campo != "valor estimado":
        motivo += f"; el valor estimado ({euros(lic.valor_estimado)}) sí es menor: revisar"
    raise _Descarte(motivo)


def _lote_es_ti(lote: Lote, filtro: Filtro) -> bool:
    if any(c.startswith(tuple(filtro.cpv_prefijos)) for c in lote.cpv):
        return True
    return bool(_buscar(lote.nombre or "", _patron_keywords(_keywords(filtro))))


# ── Temática (S5) ────────────────────────────────────────────────────────────


def _analizar_tematica(lic: Licitacion, filtro: Filtro) -> _Tematica:
    texto = " | ".join([lic.titulo, *(lt.nombre or "" for lt in lic.lotes)])
    no_ti = tuple(filtro.cpv_no_ti)
    return _Tematica(
        cpv_ti=[c for c in lic.cpv if c.startswith(tuple(filtro.cpv_prefijos)) and not (no_ti and c.startswith(no_ti))],
        cpv_hardware=[
            c
            for c in lic.cpv
            if (filtro.cpv_hardware and c.startswith(tuple(filtro.cpv_hardware))) or (no_ti and c.startswith(no_ti))
        ],
        cpv_ambiguos=[c for c in lic.cpv if filtro.cpv_dudosos and c.startswith(tuple(filtro.cpv_dudosos))],
        keywords=_buscar(texto, _patron_keywords(_keywords(filtro))),
        negativas=_buscar(texto, _patron_keywords(tuple(("neg", k) for k in filtro.keywords_negativas))),
    )


PALABRA_CLAVE = "palabra clave de web, software o IA"


def _decidir_tematica(t: _Tematica) -> tuple[str, str]:
    if t.cpv_ti:
        return "incluir", f"CPV de software o informática: {', '.join(t.cpv_ti)}"
    claves = f"({', '.join(t.keywords)})"
    hardware = f"CPV de hardware ({', '.join(t.cpv_hardware)})"
    if t.keywords and t.negativas:
        return "descartar", f"palabra clave negativa ({', '.join(t.negativas)}) junto a {PALABRA_CLAVE} {claves}"
    if t.keywords and t.cpv_hardware:
        return "dudoso", f"{hardware} con {PALABRA_CLAVE} {claves}"
    if t.keywords and t.cpv_ambiguos:
        return "dudoso", f"CPV ambiguo ({', '.join(t.cpv_ambiguos)}) con {PALABRA_CLAVE} {claves}"
    if t.keywords:
        return "dudoso", f"{PALABRA_CLAVE} sin CPV de software o informática {claves}"
    if t.cpv_hardware:
        return "descartar", f"{hardware} sin {PALABRA_CLAVE}"
    return "descartar", "sin CPV ni palabra clave de web, software o IA"


def _keywords(filtro: Filtro) -> tuple[tuple[str, str], ...]:
    return tuple((idioma, k) for idioma, lista in sorted(filtro.keywords.items()) for k in lista)


@lru_cache(maxsize=32)
def _patron_keywords(keywords: tuple[tuple[str, str], ...]) -> list[tuple[str, re.Pattern[str]]]:
    """Coincidencia al inicio de palabra (admite plurales y flexiones: «aplicaciones», «aplikazioa»)."""
    return [(f"{idioma}: {k}", re.compile(r"(?<![a-z0-9])" + _con_plurales(normalizar(k)))) for idioma, k in keywords]


def _con_plurales(frase: str) -> str:
    """'plataforma elevadora' casa también con 'plataformas elevadoras' (-s/-es tras cada palabra intermedia)."""
    palabras = [re.escape(p) for p in frase.split(" ")]
    return r"(?:s|es)?\s+".join(palabras)


def _buscar(texto: str, patrones: list[tuple[str, re.Pattern[str]]]) -> list[str]:
    normal = normalizar(texto)
    vistos: list[str] = []
    for etiqueta, patron in patrones:
        valor = etiqueta.removeprefix("neg: ")
        if patron.search(normal) and valor not in vistos:
            vistos.append(valor)
    return vistos


# ── Contratos menores (S4: solo se cuentan) ──────────────────────────────────


def es_menor_ti_del_dia(lic: Licitacion, fecha: date, filtro: Filtro, dia_updated: date | None = None) -> bool:
    """Contrato menor con alguna publicación el día `fecha`, importe < máximo y señal de la temática."""
    del_dia = any(p.fecha == fecha for p in lic.publicaciones) or (not lic.publicaciones and dia_updated == fecha)
    if not del_dia:
        return False
    importe = lic.importe_sin_iva if lic.importe_sin_iva is not None else lic.valor_estimado
    if importe is not None and importe >= filtro.importe_max:
        return False
    t = _analizar_tematica(lic, filtro)
    return bool(t.cpv_ti or (t.keywords and not t.negativas))
