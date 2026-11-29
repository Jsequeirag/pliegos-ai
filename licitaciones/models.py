"""Modelos de dominio (specs/data-model.md).

Los modelos de la extracción (`ExtraccionPliegos` y sus partes) reflejan
`specs/contracts/extraccion.schema.json`; un test comprueba que no se desalinean.
Las fechas con hora deben llevar zona horaria (regla de integridad: ISO 8601 con zona).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

TipoDocumento = Literal["PCAP", "PPT", "ANEXO", "OTRO"]


class Modelo(BaseModel):
    """Base: sin campos extra, para que un error de nombre no pase en silencio."""

    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


# ── Licitación (datos estructurados del XML CODICE) ──────────────────────────


class Publicacion(Modelo):
    """Una entrada de `ValidNoticeInfo`."""

    tipo: str  # DOC_CN, DOC_PIN, DOC_CAN_ADJ…
    fecha: date
    medio: str | None = None  # BOE, DOUE, Perfil del contratante…


class CriterioXml(Modelo):
    """Criterio de adjudicación declarado en el XML (`AwardingCriteria`); apoyo al baremo."""

    descripcion: str
    tipo: str | None = None  # código CODICE (objetivo / subjetivo)
    puntos: float | None = None
    lote: str | None = None


class RefDocumento(Modelo):
    """Documento enlazado en el XML (`LegalDocumentReference`, `TechnicalDocumentReference`…)."""

    tipo: TipoDocumento
    nombre: str
    url: str


class Lote(Modelo):
    licitacion_id: int | None = None
    lote_id: str
    nombre: str | None = None
    importe_sin_iva: float | None = None
    importe_con_iva: float | None = None
    cpv: list[str] = Field(default_factory=list)


class Licitacion(Modelo):
    id: int | None = None
    expediente: str
    expediente_norm: str
    organo: str
    organo_nif: str | None = None
    dependencia: str | None = None
    titulo: str
    enlace: str
    id_entry: str
    fuentes: list[str] = Field(default_factory=list)  # ["643", "1044"]
    updated: AwareDatetime
    estado: str | None = None  # PUB, EV, ADJ, RES, ANUL…
    tipo_contrato: str | None = None
    procedimiento: str | None = None
    importe_sin_iva: float | None = None
    importe_con_iva: float | None = None
    valor_estimado: float | None = None
    importe_fuente: Literal["presupuesto_sin_iva", "valor_estimado"] | None = None
    cpv: list[str] = Field(default_factory=list)  # incluye los de los lotes
    duracion_xml: str | None = None
    prorroga_xml: str | None = None
    fin_plazo_xml: AwareDatetime | None = None
    presentacion_xml: str | None = None
    publicaciones: list[Publicacion] = Field(default_factory=list)
    fecha_anuncio_licitacion: date | None = None
    fecha_fuente: Literal["doc_cn", "aproximada"] | None = None
    criterios_xml: list[CriterioXml] = Field(default_factory=list)
    lotes: list[Lote] = Field(default_factory=list)
    documentos: list[RefDocumento] = Field(default_factory=list)


# ── Filtro ───────────────────────────────────────────────────────────────────


class Decision(Modelo):
    licitacion_id: int | None = None
    fecha_objetivo: date
    estado: Literal["incluir", "descartar", "dudoso"]
    motivos: list[str] = Field(default_factory=list)
    llm_confianza: float | None = Field(None, ge=0, le=1)
    llm_motivo: str | None = None
    por_lote: bool = False
    lotes_incluidos: list[str] = Field(default_factory=list)
    senal_ti: bool = False  # algún indicio TI (CPV o palabra clave): si se descarta, va a Descartes relevantes


# ── Documentos ───────────────────────────────────────────────────────────────


class Documento(Modelo):
    id: int | None = None
    licitacion_id: int | None = None
    tipo: TipoDocumento
    nombre: str
    url: str
    sha1: str | None = None
    ruta_local: Path | None = None
    mime: str | None = None
    paginas: int | None = Field(None, ge=0)
    estado: Literal["ok", "error", "no_publicado"] = "ok"
    error: str | None = None


class DocPagina(Modelo):
    documento_id: int | None = None
    pagina: int = Field(ge=1)
    texto: str
    metodo: Literal["pdfplumber", "ocr", "docx", "html"]
    chars: int = Field(ge=0)

    @model_validator(mode="before")
    @classmethod
    def _contar_chars(cls, datos: Any) -> Any:
        """Si no viene `chars`, se calcula del texto sin espacios de los extremos."""
        if isinstance(datos, dict) and datos.get("chars") is None and isinstance(datos.get("texto"), str):
            return {**datos, "chars": len(datos["texto"].strip())}
        return datos


# ── Extracción IA (contrato contracts/extraccion.schema.json) ────────────────


class Campo(Modelo):
    valor: str | None
    cita: str | None
    documento: TipoDocumento | None
    pagina: int | None


class Importe(Modelo):
    valor: float | None
    cita: str | None
    documento: TipoDocumento | None
    pagina: int | None


class EsTi(Modelo):
    valor: bool
    motivo: str


class QuePiden(Modelo):
    resumen: str
    objeto: Campo


class CuantoPagan(Modelo):
    importe_sin_iva: Importe
    importe_con_iva: Importe
    valor_estimado: Importe
    duracion: Campo
    prorrogas: Campo
    forma_pago: Campo


class CriterioBaremo(Modelo):
    lote: str | None
    criterio: str
    tipo: Literal["automatico", "juicio_valor"]
    puntos: float | None
    como_se_calcula: str
    cita: str | None
    documento: TipoDocumento | None
    pagina: int | None


class Baremo(Modelo):
    criterios: list[CriterioBaremo]
    formula_precio: Campo
    baja_temeraria: Campo
    total_puntos: float | None


class Cierre(Modelo):
    fecha_hora: Campo
    donde_presentar: Campo


class ExtraccionPliegos(Modelo):
    """Salida estructurada de Sonnet por licitación."""

    que_piden: QuePiden
    cuanto_pagan: CuantoPagan
    baremo: Baremo
    cierre: Cierre
    es_ti: EsTi
    observaciones: str


class Discrepancia(Modelo):
    """Diferencia entre el dato del XML y el del pliego (p. ej. importe o fecha de cierre)."""

    campo: str
    valor_xml: str | None
    valor_pliego: str | None


class Extraccion(Modelo):
    licitacion_id: int | None = None
    datos: ExtraccionPliegos
    modelo: str
    tokens_in: int = Field(0, ge=0)
    tokens_out: int = Field(0, ge=0)
    coste_eur: float = Field(0.0, ge=0)
    no_verificado: list[str] = Field(default_factory=list)  # rutas de campo, p. ej. "baremo.formula_precio"
    discrepancias: list[Discrepancia] = Field(default_factory=list)
    excluida_por_pliego: bool = False
    creado: AwareDatetime


# ── Ejecuciones y caché ──────────────────────────────────────────────────────


class ErrorEtapa(Modelo):
    etapa: str
    mensaje: str
    referencia: str | None = None  # expediente, URL o documento afectado


class Run(Modelo):
    id: int | None = None
    fecha_objetivo: date
    inicio: AwareDatetime
    fin: AwareDatetime | None = None
    contadores: dict[str, dict[str, int]] = Field(default_factory=dict)  # {"filtrar": {"incluir": 12, ...}}
    tokens_haiku: int = Field(0, ge=0)
    tokens_sonnet: int = Field(0, ge=0)
    coste_eur: float = Field(0.0, ge=0)
    errores: list[ErrorEtapa] = Field(default_factory=list)


class LlmCache(Modelo):
    hash: str
    modelo: str
    respuesta_json: str
    tokens_in: int = Field(0, ge=0)
    tokens_out: int = Field(0, ge=0)
    creado: AwareDatetime


# ── Resultado del día (JSON de salida, Excel, Markdown y web) ────────────────


class FichaResultado(Modelo):
    """Una licitación incluida, con su decisión y (si se leyeron los pliegos) los 4 bloques."""

    id: int
    expediente: str
    organo: str
    organo_nif: str | None = None
    titulo: str
    enlace: str
    fuentes: list[str] = Field(default_factory=list)
    tipo_contrato: str | None = None
    fecha_publicacion: date | None = None
    fecha_fuente: Literal["doc_cn", "aproximada"] | None = None
    importe_sin_iva: float | None = None
    importe_con_iva: float | None = None
    valor_estimado: float | None = None
    importe_fuente: Literal["presupuesto_sin_iva", "valor_estimado"] | None = None
    cpv: list[str] = Field(default_factory=list)
    fin_plazo_xml: AwareDatetime | None = None
    donde_presentar_xml: str | None = None  # plataforma oficial y forma de presentación según el anuncio
    duracion_xml: str | None = None
    prorroga_xml: str | None = None
    por_lote: bool = False
    lotes_incluidos: list[str] = Field(default_factory=list)
    motivo_inclusion: list[str] = Field(default_factory=list)
    criterios_xml: list[CriterioXml] = Field(default_factory=list)
    documentos: list[RefDocumento] = Field(default_factory=list)
    extraccion: ExtraccionPliegos | None = None
    modelo_extraccion: str | None = None
    no_verificado: list[str] = Field(default_factory=list)
    discrepancias: list[Discrepancia] = Field(default_factory=list)
    excluida_por_pliego: bool = False


class DescarteResultado(Modelo):
    id: int
    expediente: str
    organo: str
    titulo: str
    enlace: str
    importe_sin_iva: float | None = None
    cpv: list[str] = Field(default_factory=list)
    motivo_descarte: list[str] = Field(default_factory=list)


class ResumenResultado(Modelo):
    candidatas: int = 0
    incluidas: int = 0
    con_pliegos_leidos: int = 0
    descartes_relevantes: int = 0
    menores_ti_del_dia: int | None = None
    campos_no_verificados: int = 0
    coste_eur: float = 0.0
    tokens_haiku: int = 0
    tokens_sonnet: int = 0


class ResultadoDia(Modelo):
    fecha: date
    generado: AwareDatetime
    es_ejemplo: bool = False  # True solo en fixtures de test; la web lo muestra como aviso
    supuestos: dict[str, str] = Field(default_factory=dict)
    resumen: ResumenResultado = Field(default_factory=ResumenResultado)
    licitaciones: list[FichaResultado] = Field(default_factory=list)
    descartes: list[DescarteResultado] = Field(default_factory=list)
