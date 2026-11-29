"""Única puerta a la API de Claude: caché por hash, contador de tokens/coste y modo sin IA.

- Caché en la tabla `llm_cache` por hash de (modelo, system, contenido, esquema, max_tokens, effort):
  repetir una fecha no vuelve a pagar ninguna llamada.
- Salida estructurada con `output_config.format` (JSON Schema); el system va marcado como cacheable
  (prompt caching de Anthropic) y lo variable (el contenido) va al final.
- `sin_ia=True`: sirve lo que ya esté en caché y, si no, devuelve None sin llamar.
- `refusal`, `max_tokens` y JSON inválido lanzan errores tipados; no se cachean, pero sus tokens
  se cuentan porque se pagan.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import requests
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from licitaciones.config import Effort, Llm
from licitaciones.models import Run

log = logging.getLogger(__name__)

BETA_FALLBACK = "server-side-fallback-2026-07-01"
# Multiplicadores sobre el precio de entrada (prompt caching de Anthropic).
FACTOR_ESCRITURA_CACHE = 1.25
FACTOR_LECTURA_CACHE = 0.1


class LlmError(Exception):
    """Error en una llamada al LLM."""


class _Reintentable(Exception):
    pass


class LlmRechazo(LlmError):
    def __init__(self, modelo: str, categoria: str | None, explicacion: str | None) -> None:
        super().__init__(f"{modelo} rechazó la petición (categoría: {categoria or 'sin categoría'})")
        self.categoria = categoria
        self.explicacion = explicacion


class LlmTruncada(LlmError):
    """La respuesta se cortó por `max_tokens`."""


class LlmSalidaInvalida(LlmError):
    """La respuesta no trae un bloque de texto con JSON válido."""


@dataclass(frozen=True)
class RespuestaLlm:
    datos: dict[str, Any]
    modelo: str  # el que respondió (puede ser el de fallback)
    tokens_in: int
    tokens_out: int
    coste_eur: float  # 0 si sale de caché
    desde_cache: bool


@dataclass
class ContadorModelo:
    llamadas: int = 0
    aciertos_cache: int = 0
    omitidas_sin_ia: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    coste_eur: float = 0.0


@dataclass
class _Uso:
    entrada: int
    salida: int
    escritura_cache: int
    lectura_cache: int

    @property
    def total_entrada(self) -> int:
        return self.entrada + self.escritura_cache + self.lectura_cache


@dataclass
class ClienteLlm:
    con: sqlite3.Connection
    config: Llm
    sin_ia: bool = False
    api_key: str | None = None
    sdk: Any = None  # anthropic.Anthropic o un doble de test; se crea al primer uso
    espera_reintento_s: float = 2.0  # OpenRouter: espera base entre reintentos (429/5xx)
    contador: dict[str, ContadorModelo] = field(default_factory=dict)

    # ── API pública ──────────────────────────────────────────────────────────

    def llamar(
        self,
        *,
        modelo: str,
        system: str,
        contenido: str,
        esquema: dict[str, Any],
        max_tokens: int,
        effort: Effort,
    ) -> RespuestaLlm | None:
        clave = self._hash(modelo, system, contenido, esquema, max_tokens, effort)
        cuenta = self._cuenta(modelo)

        en_cache = self._leer_cache(clave)
        if en_cache is not None:
            cuenta.aciertos_cache += 1
            return en_cache

        if self.sin_ia:
            cuenta.omitidas_sin_ia += 1
            log.info("Modo sin IA: se omite la llamada a %s", modelo)
            return None

        if self.config.proveedor == "openrouter":
            cuerpo = self._post_openrouter(
                _peticion_openrouter(self.config, modelo, system, contenido, esquema, max_tokens)
            )
            modelo_real = self._modelo_canonico(str(cuerpo.get("model") or modelo))
            uso = _uso_openrouter(cuerpo)
            coste_usd = (cuerpo.get("usage") or {}).get("cost")
            coste = (
                float(coste_usd) * self.config.eur_por_usd
                if isinstance(coste_usd, int | float)
                else self._coste(modelo_real, modelo, uso)
            )
            self._contabilizar(modelo_real, uso, coste)
            datos = _json_openrouter(cuerpo, modelo_real)
        else:
            respuesta = self._crear_anthropic(self._peticion(modelo, system, contenido, esquema, max_tokens, effort))
            modelo_real = str(getattr(respuesta, "model", None) or modelo)
            uso = _leer_uso(respuesta)
            coste = self._coste(modelo_real, modelo, uso)
            self._contabilizar(modelo_real, uso, coste)
            datos = _extraer_json(respuesta, modelo_real)

        self._guardar_cache(clave, modelo_real, datos, uso)
        return RespuestaLlm(datos, modelo_real, uso.total_entrada, uso.salida, coste, desde_cache=False)

    # ── OpenRouter ───────────────────────────────────────────────────────────

    def _modelo_canonico(self, modelo_openrouter: str) -> str:
        """'anthropic/claude-sonnet-5.5' → 'claude-sonnet-5-5' (para precios y contadores)."""
        inverso = {v: k for k, v in self.config.modelos_openrouter.items()}
        return inverso.get(modelo_openrouter, modelo_openrouter)

    def _post_openrouter(self, peticion: dict[str, Any]) -> dict[str, Any]:
        if not self.api_key:
            raise LlmError("Falta OPENROUTER_API_KEY en .env (o usa --sin-ia)")
        cabeceras = {"Authorization": f"Bearer {self.api_key}", "X-Title": "pliegos-ai"}
        reintentos = Retrying(
            stop=stop_after_attempt(3),
            wait=wait_exponential(multiplier=self.espera_reintento_s, max=30),
            retry=retry_if_exception_type(_Reintentable),
            reraise=True,
        )

        def enviar() -> dict[str, Any]:
            try:
                r = requests.post(self.config.openrouter_url, json=peticion, headers=cabeceras, timeout=600)
            except requests.RequestException as exc:  # conexión, timeout, respuesta cortada…
                raise _Reintentable(str(exc)) from exc
            if r.status_code == 429 or r.status_code >= 500:
                raise _Reintentable(f"HTTP {r.status_code}: {r.text[:200]}")
            if r.status_code != 200:
                raise LlmError(f"OpenRouter respondió HTTP {r.status_code}: {r.text[:300]}")
            try:
                cuerpo = r.json()
            except ValueError as exc:
                raise LlmSalidaInvalida(f"OpenRouter devolvió una respuesta que no es JSON: {r.text[:200]}") from exc
            if not isinstance(cuerpo, dict):
                raise LlmSalidaInvalida("OpenRouter devolvió un JSON que no es un objeto")
            return cuerpo

        try:
            return reintentos(enviar)
        except _Reintentable as exc:
            raise LlmError(f"OpenRouter no disponible tras reintentos: {exc}") from exc

    def volcar_en_run(self, run: Run) -> Run:
        """Suma tokens y coste del contador al registro de la ejecución."""
        haiku = sum(c.tokens_in + c.tokens_out for m, c in self.contador.items() if "haiku" in m)
        sonnet = sum(c.tokens_in + c.tokens_out for m, c in self.contador.items() if "sonnet" in m)
        coste = sum(c.coste_eur for c in self.contador.values())
        return run.model_copy(
            update={
                "tokens_haiku": run.tokens_haiku + haiku,
                "tokens_sonnet": run.tokens_sonnet + sonnet,
                "coste_eur": run.coste_eur + coste,
            }
        )

    # ── Petición ─────────────────────────────────────────────────────────────

    def _peticion(
        self, modelo: str, system: str, contenido: str, esquema: dict[str, Any], max_tokens: int, effort: Effort
    ) -> dict[str, Any]:
        peticion: dict[str, Any] = {
            "model": modelo,
            "max_tokens": max_tokens,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": contenido}],
            "output_config": {"effort": effort, "format": {"type": "json_schema", "schema": esquema}},
        }
        if self.config.fallback_rechazo and modelo in self.config.modelos_con_fallback:
            peticion["betas"] = [BETA_FALLBACK]
            peticion["fallbacks"] = "default"
        return peticion

    def _crear_anthropic(self, peticion: dict[str, Any]) -> Any:
        """Llama al SDK; sus errores (red, 429 tras reintentos, clave inválida…) se convierten en `LlmError`."""
        import anthropic

        try:
            return self._cliente().beta.messages.create(**peticion)
        except anthropic.APIError as exc:
            raise LlmError(f"API de Anthropic: {exc}") from exc

    def _cliente(self) -> Any:
        if self.sdk is None:
            import anthropic  # import diferido: el modo sin IA y los tests no lo necesitan

            self.sdk = anthropic.Anthropic(api_key=self.api_key) if self.api_key else anthropic.Anthropic()
        return self.sdk

    # ── Caché ────────────────────────────────────────────────────────────────

    @staticmethod
    def _hash(modelo: str, system: str, contenido: str, esquema: dict[str, Any], max_tokens: int, effort: str) -> str:
        clave = json.dumps(
            {
                "modelo": modelo,
                "system": system,
                "contenido": contenido,
                "esquema": esquema,
                "max_tokens": max_tokens,
                "effort": effort,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(clave.encode("utf-8")).hexdigest()

    def _leer_cache(self, clave: str) -> RespuestaLlm | None:
        fila = self.con.execute(
            "SELECT modelo, respuesta_json, tokens_in, tokens_out FROM llm_cache WHERE hash = ?", (clave,)
        ).fetchone()
        if fila is None:
            return None
        return RespuestaLlm(
            datos=json.loads(fila["respuesta_json"]),
            modelo=fila["modelo"],
            tokens_in=fila["tokens_in"],
            tokens_out=fila["tokens_out"],
            coste_eur=0.0,
            desde_cache=True,
        )

    def _guardar_cache(self, clave: str, modelo: str, datos: dict[str, Any], uso: _Uso) -> None:
        with self.con:
            self.con.execute(
                "INSERT OR REPLACE INTO llm_cache (hash, modelo, respuesta_json, tokens_in, tokens_out, creado)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    clave,
                    modelo,
                    json.dumps(datos, ensure_ascii=False),
                    uso.total_entrada,
                    uso.salida,
                    datetime.now(UTC).isoformat(),
                ),
            )

    # ── Coste ────────────────────────────────────────────────────────────────

    def _cuenta(self, modelo: str) -> ContadorModelo:
        return self.contador.setdefault(modelo, ContadorModelo())

    def _coste(self, modelo_real: str, modelo_pedido: str, uso: _Uso) -> float:
        precio = self.config.precios_usd_mtok.get(modelo_real) or self.config.precios_usd_mtok.get(modelo_pedido)
        if precio is None:
            log.warning("Sin precio configurado para %s: coste 0", modelo_real)
            return 0.0
        usd = (
            uso.entrada * precio.entrada
            + uso.escritura_cache * precio.entrada * FACTOR_ESCRITURA_CACHE
            + uso.lectura_cache * precio.entrada * FACTOR_LECTURA_CACHE
            + uso.salida * precio.salida
        ) / 1_000_000
        return usd * self.config.eur_por_usd

    def _contabilizar(self, modelo: str, uso: _Uso, coste: float) -> None:
        cuenta = self._cuenta(modelo)
        cuenta.llamadas += 1
        cuenta.tokens_in += uso.total_entrada
        cuenta.tokens_out += uso.salida
        cuenta.coste_eur += coste


def _leer_uso(respuesta: Any) -> _Uso:
    usage = respuesta.usage
    return _Uso(
        entrada=int(usage.input_tokens or 0),
        salida=int(usage.output_tokens or 0),
        escritura_cache=int(getattr(usage, "cache_creation_input_tokens", 0) or 0),
        lectura_cache=int(getattr(usage, "cache_read_input_tokens", 0) or 0),
    )


def _extraer_json(respuesta: Any, modelo: str) -> dict[str, Any]:
    """Comprueba `stop_reason` antes de leer y devuelve el JSON del primer bloque de texto."""
    if respuesta.stop_reason == "refusal":
        detalles = getattr(respuesta, "stop_details", None)
        raise LlmRechazo(modelo, getattr(detalles, "category", None), getattr(detalles, "explanation", None))
    if respuesta.stop_reason == "max_tokens":
        raise LlmTruncada(f"{modelo}: respuesta cortada por max_tokens")
    if respuesta.stop_reason != "end_turn":
        raise LlmSalidaInvalida(f"{modelo}: stop_reason inesperado '{respuesta.stop_reason}'")

    texto = next((b.text for b in respuesta.content if getattr(b, "type", None) == "text"), None)
    if texto is None:
        raise LlmSalidaInvalida(f"{modelo}: la respuesta no tiene bloque de texto")
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as exc:
        raise LlmSalidaInvalida(f"{modelo}: JSON inválido ({exc})") from exc
    if not isinstance(datos, dict):
        raise LlmSalidaInvalida(f"{modelo}: se esperaba un objeto JSON")
    return datos


# ── OpenRouter (API compatible con Chat Completions) ─────────────────────────


def _peticion_openrouter(
    config: Llm, modelo: str, system: str, contenido: str, esquema: dict[str, Any], max_tokens: int
) -> dict[str, Any]:
    return {
        "model": config.modelos_openrouter.get(modelo, modelo),
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]},
            {"role": "user", "content": contenido},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "respuesta", "strict": True, "schema": esquema},
        },
        # Solo proveedores que respetan el JSON Schema (si no, OpenRouter devuelve error en vez de ignorarlo)
        "provider": {"require_parameters": True},
    }


def _uso_openrouter(cuerpo: dict[str, Any]) -> _Uso:
    usage = cuerpo.get("usage") or {}
    detalles = usage.get("prompt_tokens_details") or {}
    lectura = int(detalles.get("cached_tokens") or 0)
    escritura = int(detalles.get("cache_write_tokens") or 0)
    entrada = max(int(usage.get("prompt_tokens") or 0) - lectura - escritura, 0)
    return _Uso(
        entrada=entrada,
        salida=int(usage.get("completion_tokens") or 0),
        escritura_cache=escritura,
        lectura_cache=lectura,
    )


def _json_openrouter(cuerpo: dict[str, Any], modelo: str) -> dict[str, Any]:
    """Comprueba `finish_reason` y `refusal` antes de leer el JSON de `choices[0].message.content`."""
    opciones = cuerpo.get("choices") or []
    if not opciones:
        raise LlmSalidaInvalida(f"{modelo}: respuesta sin choices ({str(cuerpo)[:200]})")
    opcion = opciones[0]
    mensaje = opcion.get("message") or {}
    final = opcion.get("finish_reason")
    if opcion.get("error"):
        raise LlmSalidaInvalida(f"{modelo}: error del proveedor {opcion['error']}")
    if final == "content_filter" or mensaje.get("refusal"):
        raise LlmRechazo(modelo, opcion.get("native_finish_reason") or final, mensaje.get("refusal"))
    if final == "length":
        raise LlmTruncada(f"{modelo}: respuesta cortada por max_tokens")
    texto = mensaje.get("content")
    if not isinstance(texto, str) or not texto.strip():
        raise LlmSalidaInvalida(f"{modelo}: respuesta sin contenido (finish_reason={final})")
    try:
        datos = json.loads(texto)
    except json.JSONDecodeError as exc:
        raise LlmSalidaInvalida(f"{modelo}: JSON inválido ({exc})") from exc
    if not isinstance(datos, dict):
        raise LlmSalidaInvalida(f"{modelo}: se esperaba un objeto JSON")
    return datos
