"""Parser CODICE (ATOM de PLACSP) → modelos `Licitacion`.

Busca por nombre local de etiqueta (ignora prefijos de namespace). Reglas con datos reales
(ver plan.md → Desviaciones, T021):
- `fecha_anuncio_licitacion` = primera fecha DOC_CN; las DOC_CN posteriores son rectificaciones.
  Sin DOC_CN: primera publicación que no sea anuncio previo ni posterior a la licitación
  (`aproximada`); sin ninguna publicación: `updated` en la zona del pipeline (`aproximada`).
- `organo_nif` solo del `PartyIdentification/ID` con `schemeName="NIF"`.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Literal
from zoneinfo import ZoneInfo

from lxml import etree
from pydantic import ValidationError

from licitaciones.models import CriterioXml, Licitacion, Lote, Publicacion, RefDocumento

log = logging.getLogger(__name__)

AVISO_LICITACION = "DOC_CN"
PREFIJO_ANUNCIO_PREVIO = "DOC_PIN"
# Avisos posteriores a la licitación: nunca sirven como fecha de publicación de la licitación.
AVISOS_POSTERIORES = frozenset({"DOC_CAN_ADJ", "DOC_FORM", "DOC_MOD", "ANUL_CN", "DESISTIMIENTO"})
HORA_CIERRE_POR_DEFECTO = time(23, 59)

_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True)
_SEPARADORES_REPETIDOS = re.compile(r"([/\-_.])\1+")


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
    errores: list[str] = field(default_factory=list)  # entradas que no se pudieron leer, con motivo


# ── Utilidades XML ───────────────────────────────────────────────────────────


def _nombre(e: etree._Element) -> str:
    return etree.QName(e).localname if isinstance(e.tag, str) else ""


def _hijos(e: etree._Element | None, nombre: str) -> Iterator[etree._Element]:
    if e is None:
        return
    for h in e:
        if _nombre(h) == nombre:
            yield h


def _hijo(e: etree._Element | None, *ruta: str) -> etree._Element | None:
    for nombre in ruta:
        e = next(_hijos(e, nombre), None)
        if e is None:
            return None
    return e


def _texto(e: etree._Element | None, *ruta: str) -> str | None:
    nodo = _hijo(e, *ruta) if ruta else e
    if nodo is None or nodo.text is None:
        return None
    limpio = nodo.text.strip()
    return limpio or None


def _numero(e: etree._Element | None, *ruta: str) -> float | None:
    valor = _texto(e, *ruta)
    if valor is None:
        return None
    try:
        return float(valor)
    except ValueError:
        log.warning("Importe no numérico ignorado: %r", valor)
        return None


def _fecha(valor: str | None) -> date | None:
    """`2026-11-19` o `2026-10-16+02:00` → date (se ignora el desfase)."""
    if not valor:
        return None
    try:
        return date.fromisoformat(valor[:10])
    except ValueError:
        log.warning("Fecha no válida ignorada: %r", valor)
        return None


# ── Normalización ────────────────────────────────────────────────────────────


def normalizar_expediente(expediente: str) -> str:
    """Mayúsculas, sin espacios y sin separadores repetidos (`exp//2026--01` → `EXP/2026-01`)."""
    sin_espacios = re.sub(r"\s+", "", expediente).upper()
    return _SEPARADORES_REPETIDOS.sub(r"\1", sin_espacios)


# ── Feed ─────────────────────────────────────────────────────────────────────


def parsear_feed(contenido: bytes, fuente: str, zona: str = "Europe/Madrid") -> FeedParseado:
    """Lee una página ATOM completa. Lanza `FeedInvalido` si el XML está roto o truncado."""
    try:
        raiz = etree.fromstring(contenido, parser=_PARSER)
    except etree.XMLSyntaxError as exc:
        raise FeedInvalido(f"XML inválido o truncado: {exc}") from exc
    if _nombre(raiz) != "feed":
        raise FeedInvalido(f"Se esperaba <feed>, llegó <{_nombre(raiz)}>")

    tz = ZoneInfo(zona)
    resultado = FeedParseado()
    for nodo in raiz:
        nombre = _nombre(nodo)
        if nombre == "link" and nodo.get("rel") == "next":
            resultado.siguiente = nodo.get("href")
        elif nombre == "deleted-entry":
            resultado.eliminadas.append(_eliminada(nodo))
        elif nombre == "entry":
            try:
                resultado.licitaciones.append(parsear_entrada(nodo, fuente, tz))
            except (ValueError, ValidationError) as exc:
                id_entry = _texto(nodo, "id") or "?"
                log.warning("Entrada no leída (%s): %s", id_entry, exc)
                resultado.errores.append(f"{id_entry}: {exc}")
    return resultado


def _eliminada(nodo: etree._Element) -> EntradaEliminada:
    comentario = _hijo(nodo, "comment")
    return EntradaEliminada(
        id_entry=nodo.get("ref", ""),
        cuando=datetime.fromisoformat(nodo.get("when", "")),
        motivo=comentario.get("type") if comentario is not None else None,
    )


# ── Entrada ──────────────────────────────────────────────────────────────────


def parsear_entrada(entrada: etree._Element, fuente: str, tz: ZoneInfo) -> Licitacion:
    id_entry = _texto(entrada, "id")
    updated_txt = _texto(entrada, "updated")
    if not id_entry or not updated_txt:
        raise ValueError("entrada sin id o sin updated")
    updated = datetime.fromisoformat(updated_txt)
    enlace = next((link.get("href") for link in _hijos(entrada, "link") if link.get("href")), None) or id_entry

    estado = _hijo(entrada, "ContractFolderStatus")
    if estado is None:
        raise ValueError("entrada sin ContractFolderStatus")

    expediente = _texto(estado, "ContractFolderID")
    if expediente is None:
        log.warning("Entrada %s sin ContractFolderID: se usa el id de la entrada", id_entry)
        expediente = id_entry

    parte = _hijo(estado, "LocatedContractingParty")
    proyecto = _hijo(estado, "ProcurementProject")
    presupuesto = _hijo(proyecto, "BudgetAmount")
    proceso = _hijo(estado, "TenderingProcess")

    lotes = [_lote(lot) for lot in _hijos(estado, "ProcurementProjectLot")]
    importe_sin_iva = _numero(presupuesto, "TaxExclusiveAmount")
    valor_estimado = _numero(presupuesto, "EstimatedOverallContractAmount")
    publicaciones = _publicaciones(estado)
    fecha_anuncio, fecha_fuente = fecha_anuncio_licitacion(publicaciones, updated, tz)

    return Licitacion(
        expediente=expediente,
        expediente_norm=normalizar_expediente(expediente),
        organo=_texto(parte, "Party", "PartyName", "Name") or "(órgano no indicado)",
        organo_nif=_nif(parte),
        dependencia=_texto(parte, "ParentLocatedParty", "PartyName", "Name"),
        titulo=_texto(proyecto, "Name") or _texto(entrada, "title") or expediente,
        enlace=enlace,
        id_entry=id_entry,
        fuentes=[fuente],
        updated=updated,
        estado=_texto(estado, "ContractFolderStatusCode"),
        tipo_contrato=_texto(proyecto, "TypeCode"),
        procedimiento=_texto(proceso, "ProcedureCode"),
        importe_sin_iva=importe_sin_iva,
        importe_con_iva=_numero(presupuesto, "TotalAmount"),
        valor_estimado=valor_estimado,
        importe_fuente=(
            "presupuesto_sin_iva"
            if importe_sin_iva is not None
            else "valor_estimado"
            if valor_estimado is not None
            else None
        ),
        cpv=_sin_repetir([*_cpvs(proyecto), *(c for lt in lotes for c in lt.cpv)]),
        duracion_xml=_duracion(proyecto),
        prorroga_xml=(
            _texto(proyecto, "ContractExtension", "OptionValidityPeriod", "Description")
            or _texto(proyecto, "ContractExtension", "OptionsDescription")
        ),
        fin_plazo_xml=_fin_plazo(proceso, tz),
        presentacion_xml=_texto(proceso, "SubmissionMethodCode"),
        publicaciones=publicaciones,
        fecha_anuncio_licitacion=fecha_anuncio,
        fecha_fuente=fecha_fuente,
        criterios_xml=_criterios(estado),
        lotes=lotes,
        documentos=_documentos(estado),
    )


_TIPOS_REFERENCIA = {
    "LegalDocumentReference": "PCAP",
    "TechnicalDocumentReference": "PPT",
    "AdditionalDocumentReference": "ANEXO",
}


def _documentos(estado: etree._Element) -> list[RefDocumento]:
    """PCAP, PPT y anexos enlazados; y los `GeneralDocument` (modificaciones, informes) como OTRO."""
    documentos: list[RefDocumento] = []
    for nodo in estado:
        nombre_nodo = _nombre(nodo)
        if nombre_nodo in _TIPOS_REFERENCIA:
            url = _texto(nodo, "Attachment", "ExternalReference", "URI")
            if url:
                documentos.append(
                    RefDocumento.model_validate(
                        {"tipo": _TIPOS_REFERENCIA[nombre_nodo], "nombre": _texto(nodo, "ID") or url, "url": url}
                    )
                )
        elif nombre_nodo == "GeneralDocument":
            referencia = _hijo(nodo, "GeneralDocumentDocumentReference")
            externa = _hijo(referencia, "Attachment", "ExternalReference")
            url = _texto(externa, "URI")
            if url:
                nombre = _texto(externa, "FileName") or _texto(referencia, "ID") or url
                documentos.append(RefDocumento(tipo="OTRO", nombre=nombre, url=url))
    return documentos


def _nif(parte: etree._Element | None) -> str | None:
    for identificacion in _hijos(_hijo(parte, "Party"), "PartyIdentification"):
        nodo = _hijo(identificacion, "ID")
        if nodo is not None and nodo.get("schemeName") == "NIF":
            return _texto(nodo)
    return None


def _cpvs(proyecto: etree._Element | None) -> list[str]:
    codigos = (_texto(rc, "ItemClassificationCode") for rc in _hijos(proyecto, "RequiredCommodityClassification"))
    return [c for c in codigos if c]


def _sin_repetir(valores: list[str]) -> list[str]:
    return list(dict.fromkeys(valores))


def _lote(nodo: etree._Element) -> Lote:
    proyecto = _hijo(nodo, "ProcurementProject")
    presupuesto = _hijo(proyecto, "BudgetAmount")
    return Lote(
        lote_id=_texto(nodo, "ID") or "?",
        nombre=_texto(proyecto, "Name"),
        importe_sin_iva=_numero(presupuesto, "TaxExclusiveAmount"),
        importe_con_iva=_numero(presupuesto, "TotalAmount"),
        cpv=_sin_repetir(_cpvs(proyecto)),
    )


def _duracion(proyecto: etree._Element | None) -> str | None:
    periodo = _hijo(proyecto, "PlannedPeriod")
    medida = _hijo(periodo, "DurationMeasure")
    valor = _texto(medida)
    if medida is not None and valor:
        unidad = medida.get("unitCode")
        return f"{valor} {unidad}" if unidad else valor
    inicio, fin = _texto(periodo, "StartDate"), _texto(periodo, "EndDate")
    if inicio or fin:
        return f"{inicio or ''}/{fin or ''}"
    return None


def _fin_plazo(proceso: etree._Element | None, tz: ZoneInfo) -> datetime | None:
    periodo = _hijo(proceso, "TenderSubmissionDeadlinePeriod")
    dia = _fecha(_texto(periodo, "EndDate"))
    if dia is None:
        return None
    hora_txt = _texto(periodo, "EndTime")
    try:
        hora = time.fromisoformat(hora_txt[:8]) if hora_txt else HORA_CIERRE_POR_DEFECTO
    except ValueError:
        hora = HORA_CIERRE_POR_DEFECTO
    return datetime.combine(dia, hora, tzinfo=tz)


def _criterios(estado: etree._Element) -> list[CriterioXml]:
    """Criterios generales (lote None) y después los de cada lote, en orden del XML."""
    grupos: list[tuple[str | None, etree._Element | None]] = [(None, estado)]
    grupos += [(_texto(lot, "ID"), lot) for lot in _hijos(estado, "ProcurementProjectLot")]
    criterios: list[CriterioXml] = []
    for lote, contenedor in grupos:
        for nodo in _hijos(_hijo(contenedor, "TenderingTerms", "AwardingTerms"), "AwardingCriteria"):
            criterios.append(
                CriterioXml(
                    descripcion=_texto(nodo, "Description") or "(sin descripción)",
                    tipo=_texto(nodo, "AwardingCriteriaTypeCode"),
                    puntos=_numero(nodo, "WeightNumeric"),
                    lote=lote,
                )
            )
    return criterios


# ── Publicaciones y fecha de anuncio (S1) ────────────────────────────────────


def _publicaciones(estado: etree._Element) -> list[Publicacion]:
    """Una `Publicacion` por cada (aviso, medio, IssueDate), en orden del XML."""
    publicaciones: list[Publicacion] = []
    for aviso in _hijos(estado, "ValidNoticeInfo"):
        tipo = _texto(aviso, "NoticeTypeCode")
        if tipo is None:
            continue
        for situacion in _hijos(aviso, "AdditionalPublicationStatus"):
            medio = _texto(situacion, "PublicationMediaName")
            for referencia in _hijos(situacion, "AdditionalPublicationDocumentReference"):
                fecha = _fecha(_texto(referencia, "IssueDate"))
                if fecha is not None:
                    publicaciones.append(Publicacion(tipo=tipo, fecha=fecha, medio=medio))
    return publicaciones


def fecha_anuncio_licitacion(
    publicaciones: list[Publicacion], updated: datetime, tz: ZoneInfo
) -> tuple[date | None, Literal["doc_cn", "aproximada"] | None]:
    """Fecha de publicación de la licitación según S1 y de dónde sale."""
    doc_cn = [p.fecha for p in publicaciones if p.tipo == AVISO_LICITACION]
    if doc_cn:
        return min(doc_cn), "doc_cn"
    validas = [
        p.fecha
        for p in publicaciones
        if not p.tipo.startswith(PREFIJO_ANUNCIO_PREVIO) and p.tipo not in AVISOS_POSTERIORES
    ]
    if validas:
        return min(validas), "aproximada"
    if publicaciones:
        return None, None  # solo anuncio previo o avisos posteriores: el filtro decide (Descartes)
    return updated.astimezone(tz).date(), "aproximada"
