"""Carga de la configuración: valores por defecto < config.yaml < overrides de la CLI.

El `.env` solo aporta secretos (`ANTHROPIC_API_KEY`). Cada supuesto S1–S11 de spec §2 tiene su clave,
y `supuestos()` los devuelve con el valor activo para imprimirlos en el informe.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

RUTA_CONFIG_POR_DEFECTO = Path("config.yaml")


class _Seccion(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Fuente(_Seccion):
    url: str
    activa: bool = True
    solo_conteo: bool = False


def _fuentes_por_defecto() -> dict[str, Fuente]:
    base = "https://contrataciondelsectorpublico.gob.es/sindicacion"
    return {
        "placsp": Fuente(url=f"{base}/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom"),
        "agregadas": Fuente(url=f"{base}/sindicacion_1044/PlataformasAgregadasSinMenores.atom"),
        "menores": Fuente(
            url=f"{base}/sindicacion_1143/contratosMenoresPerfilesContratantes.atom",
            solo_conteo=True,
        ),
    }


class Ingesta(_Seccion):
    modo: Literal["feed", "zip", "auto"] = "auto"
    margen_dias: int = Field(3, ge=0)
    peticiones_por_segundo: float = Field(1.0, gt=0)
    reintentos: int = Field(3, ge=0)
    timeout_s: int = Field(60, gt=0)
    user_agent: str = "pliegos-ai/0.1"


class Filtro(_Seccion):
    fecha_tipo: Literal["doc_cn_con_fallback", "solo_doc_cn"] = "doc_cn_con_fallback"
    campo_importe: Literal["presupuesto_sin_iva", "valor_estimado"] = "presupuesto_sin_iva"
    importe_max: float = Field(70_000, gt=0)
    permitir_lotes: bool = True
    excluir_anuladas: bool = True
    tipos_contrato: list[str] = Field(default_factory=list)
    cpv_prefijos: list[str] = Field(default_factory=lambda: ["72", "48"])
    cpv_hardware: list[str] = Field(default_factory=list)
    cpv_no_ti: list[str] = Field(default_factory=list)  # códigos 72/48 que son hardware o telecomunicaciones
    cpv_dudosos: list[str] = Field(default_factory=list)
    keywords: dict[Literal["es", "ca", "eu", "gl"], list[str]] = Field(default_factory=dict)
    keywords_negativas: list[str] = Field(default_factory=list)


class PrecioModelo(_Seccion):
    """USD por millón de tokens."""

    entrada: float = Field(ge=0)
    salida: float = Field(ge=0)


def _precios_por_defecto() -> dict[str, PrecioModelo]:
    return {
        "claude-haiku-5-5": PrecioModelo(entrada=0.10, salida=0.50),
        "claude-sonnet-5-5": PrecioModelo(entrada=2.00, salida=10.00),
        "claude-opus-5-5": PrecioModelo(entrada=4.00, salida=20.00),
    }


Effort = Literal["low", "medium", "high", "xhigh", "max"]


def _modelos_openrouter() -> dict[str, str]:
    return {
        "claude-haiku-5-5": "anthropic/claude-haiku-5.5",
        "claude-sonnet-5-5": "anthropic/claude-sonnet-5.5",
        "claude-opus-5-5": "anthropic/claude-opus-5.5",
    }


class Llm(_Seccion):
    # anthropic = SDK oficial (ANTHROPIC_API_KEY); openrouter = API de OpenRouter (OPENROUTER_API_KEY)
    proveedor: Literal["anthropic", "openrouter"] = "anthropic"
    openrouter_url: str = "https://openrouter.ai/api/v1/chat/completions"
    modelos_openrouter: dict[str, str] = Field(default_factory=_modelos_openrouter)
    modelo_clasificador: str = "claude-haiku-5-5"
    modelo_extractor: str = "claude-sonnet-5-5"
    modelo_revision: str = "claude-opus-5-5"
    lote_clasificador: int = Field(20, ge=1)
    umbral_confianza: float = Field(0.5, ge=0, le=1)
    max_tokens_clasificador: int = Field(4_000, gt=0)
    effort_clasificador: Effort = "low"
    max_tokens_extractor: int = Field(16_000, gt=0)
    effort_extractor: Effort = "medium"
    fallback_rechazo: bool = True
    modelos_con_fallback: list[str] = Field(default_factory=lambda: ["claude-sonnet-5-5", "claude-opus-5-5"])
    precios_usd_mtok: dict[str, PrecioModelo] = Field(default_factory=_precios_por_defecto)
    eur_por_usd: float = Field(0.92, gt=0)


class Documentos(_Seccion):
    fallback_ficha: bool = True
    ocr_min_caracteres: int = Field(50, ge=0)
    ocr_dpi: int = Field(300, gt=0)
    ocr_idioma: str = "spa"
    max_paginas_llm: int = Field(60, gt=0)
    paginas_pliego_corto: int = Field(80, gt=0)


class Validador(_Seccion):
    umbral_fuzzy: float = Field(90, ge=0, le=100)
    margen_paginas: int = Field(1, ge=0)
    tolerancia_importe_eur: float = Field(1.0, ge=0)


class Rutas(_Seccion):
    datos: Path = Path("data")
    manual: Path = Path("data/manual")  # pliegos descargados a mano: <manual>/<identificador>/PCAP.pdf…
    salida: Path = Path("output")
    web_datos: Path = Path("public/data")
    base_datos: Path = Path("data/licitaciones.db")


class Config(BaseSettings):
    """Configuración completa. Los argumentos de inicialización (YAML + CLI) mandan sobre el entorno."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="forbid")

    anthropic_api_key: SecretStr | None = None
    openrouter_api_key: SecretStr | None = None
    # Solo los usa la web (Next.js); se declaran porque comparten `.env` y extra="forbid" los rechazaría.
    next_public_base_path: str | None = None
    next_public_repo_url: str | None = None
    zona_horaria: str = "Europe/Madrid"
    fuentes: dict[str, Fuente] = Field(default_factory=_fuentes_por_defecto)
    ingesta: Ingesta = Field(default_factory=Ingesta)
    filtro: Filtro = Field(default_factory=Filtro)
    llm: Llm = Field(default_factory=Llm)
    documentos: Documentos = Field(default_factory=Documentos)
    validador: Validador = Field(default_factory=Validador)
    rutas: Rutas = Field(default_factory=Rutas)

    def supuestos(self) -> dict[str, str]:
        """Supuestos S1–S11 con el valor activo, para imprimir en el informe."""
        f = self.filtro
        fuentes = [n for n, s in self.fuentes.items() if s.activa and not s.solo_conteo]
        conteo = [n for n, s in self.fuentes.items() if s.activa and s.solo_conteo]
        return {
            "S1": f"Fecha de publicación: {f.fecha_tipo} ({self.zona_horaria})",
            "S2": f"Importe: {f.campo_importe} < {f.importe_max:,.0f} €".replace(",", "."),
            "S3": f"Lotes: {'total o lote que cumpla' if f.permitir_lotes else 'solo total'}",
            "S4": f"Fuentes: {', '.join(fuentes)}; solo conteo: {', '.join(conteo) or 'ninguna'}",
            "S5": (
                f"Temática: CPV {', '.join(f.cpv_prefijos)} o palabras clave; "
                f"dudosos con {self.llm.modelo_clasificador}"
            ),
            "S6": f"Excluir anuladas: {'sí' if f.excluir_anuladas else 'no'}",
            "S7": "Dedupe por expediente normalizado + NIF del órgano",
            "S8": "Cierre: el del XML; si el pliego da otro, se muestran ambos",
            "S9": f"Tipos de contrato: {', '.join(f.tipos_contrato) or 'todos'}",
            "S10": f"Documentos desde la ficha oficial: {'sí' if self.documentos.fallback_ficha else 'no'}",
            "S11": f"Importe con/sin IVA: {f.campo_importe}; lo dudoso por importe va a Descartes",
        }


def _fusionar(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    """Fusión profunda: `extra` sobrescribe a `base` clave a clave."""
    resultado = dict(base)
    for clave, valor in extra.items():
        if isinstance(valor, dict) and isinstance(resultado.get(clave), dict):
            resultado[clave] = _fusionar(resultado[clave], valor)
        else:
            resultado[clave] = valor
    return resultado


def parsear_overrides(pares: list[str]) -> dict[str, Any]:
    """Convierte `["filtro.importe_max=50000"]` en `{"filtro": {"importe_max": 50000}}`.

    El valor se interpreta como YAML, así que `true`, `50000` o `[72, 48]` llegan con su tipo.
    """
    resultado: dict[str, Any] = {}
    for par in pares:
        clave, sep, valor = par.partition("=")
        if not sep or not clave.strip():
            raise ValueError(f"Override inválido '{par}': usa clave.subclave=valor")
        anidado: Any = yaml.safe_load(valor)
        for parte in reversed(clave.strip().split(".")):
            anidado = {parte: anidado}
        resultado = _fusionar(resultado, anidado)
    return resultado


def cargar_config(
    ruta: Path | None = RUTA_CONFIG_POR_DEFECTO,
    overrides: list[str] | None = None,
) -> Config:
    """Carga la configuración: valores por defecto < YAML en `ruta` < overrides de la CLI."""
    datos: dict[str, Any] = {}
    if ruta is not None and ruta.exists():
        contenido = yaml.safe_load(ruta.read_text(encoding="utf-8"))
        if contenido is not None and not isinstance(contenido, dict):
            raise ValueError(f"{ruta} debe contener un mapa YAML")
        datos = contenido or {}
    datos = _fusionar(datos, parsear_overrides(overrides or []))
    return Config(**datos)
