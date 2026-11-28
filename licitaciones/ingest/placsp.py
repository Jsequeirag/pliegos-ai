"""Ingesta de los feeds ATOM de PLACSP: paginación con parada por fecha, ZIP mensual y modo auto.

- Caché en disco `data/raw/<fuente>/<sha1>.<ext>`. Las páginas históricas (URL con fecha) no cambian y se
  cachean siempre; la cabecera del feed y el ZIP del mes en curso cambian, así que su clave incluye el día
  de descarga.
- Cada página se valida (`parsear_feed`) antes de cachearla: una descarga truncada se reintenta.
- 1 petición por segundo (configurable) y reintentos con espera exponencial.
"""

from __future__ import annotations

import hashlib
import io
import logging
import re
import time
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from licitaciones.config import Fuente, Ingesta
from licitaciones.normalize.codice import FeedInvalido, FeedParseado, parsear_feed

log = logging.getLogger(__name__)

_PAGINA_HISTORICA = re.compile(r"_\d{8}_\d{6}\.atom$")


class ErrorDescarga(Exception):
    """No se pudo descargar un recurso tras los reintentos."""


class _Reintentable(Exception):
    pass


@dataclass
class Limitador:
    """Garantiza un intervalo mínimo entre peticiones."""

    peticiones_por_segundo: float
    reloj: Callable[[], float] = time.monotonic
    dormir: Callable[[float], None] = time.sleep
    _ultima: float | None = None

    def esperar(self) -> None:
        intervalo = 1.0 / self.peticiones_por_segundo
        ahora = self.reloj()
        if self._ultima is not None and ahora - self._ultima < intervalo:
            self.dormir(intervalo - (ahora - self._ultima))
        self._ultima = self.reloj()


@dataclass
class Descargador:
    config: Ingesta
    dir_raw: Path
    forzar: bool = False
    sesion: requests.Session = field(default_factory=requests.Session)
    limitador: Limitador | None = None
    espera_min_s: float = 1.0
    hoy: Callable[[], date] = date.today
    peticiones: int = 0

    def __post_init__(self) -> None:
        if self.limitador is None:
            self.limitador = Limitador(self.config.peticiones_por_segundo)
        # requests trae su propio User-Agent (python-requests/…), que el cortafuegos de PLACSP rechaza
        self.sesion.headers["User-Agent"] = self.config.user_agent

    # ── Feed ATOM ────────────────────────────────────────────────────────────

    def pagina(self, url: str, fuente: str) -> FeedParseado:
        """Descarga (o lee de caché) una página y la devuelve parseada."""
        contenido = self._obtener(url, fuente, "atom", mutable=not _PAGINA_HISTORICA.search(url), validar=True)
        return parsear_feed(contenido, fuente)

    def recorrer_feed(self, url: str, fuente: str, hasta: datetime) -> Iterator[FeedParseado]:
        """Sigue `rel=next` hasta la primera página cuyo `updated` mínimo sea anterior a `hasta`."""
        siguiente: str | None = url
        vistas: set[str] = set()
        while siguiente and siguiente not in vistas:
            vistas.add(siguiente)
            feed = self.pagina(siguiente, fuente)
            yield feed
            fechas = [lic.updated for lic in feed.licitaciones] + [e.cuando for e in feed.eliminadas]
            if fechas and min(fechas) < hasta:
                log.info("Feed %s: alcanzado %s, fin de la paginación", fuente, min(fechas).isoformat())
                return
            siguiente = feed.siguiente

    # ── ZIP mensual ──────────────────────────────────────────────────────────

    def zip_mensual(self, url_feed: str, fuente: str, anio: int, mes: int) -> Iterator[FeedParseado]:
        """Páginas ATOM del ZIP del mes (`<feed>_AAAAMM.zip`). Si no existe (404), no devuelve nada."""
        url = url_zip(url_feed, anio, mes)
        en_curso = (anio, mes) == (self.hoy().year, self.hoy().month)
        try:
            contenido = self._obtener(url, fuente, "zip", mutable=en_curso, validar=True)
        except ErrorDescarga as exc:
            log.warning("ZIP %s no disponible: %s", url, exc)
            return
        with zipfile.ZipFile(io.BytesIO(contenido)) as archivo:
            for nombre in sorted(n for n in archivo.namelist() if n.endswith(".atom")):
                try:
                    yield parsear_feed(archivo.read(nombre), fuente)
                except FeedInvalido as exc:
                    log.error("Página %s del ZIP %s inválida: %s", nombre, url, exc)

    # ── Descarga con caché ───────────────────────────────────────────────────

    def _ruta_cache(self, url: str, fuente: str, extension: str, mutable: bool) -> Path:
        clave = f"{url}|{self.hoy().isoformat()}" if mutable else url
        return self.dir_raw / fuente / f"{hashlib.sha1(clave.encode('utf-8')).hexdigest()}.{extension}"

    def _obtener(self, url: str, fuente: str, extension: str, *, mutable: bool, validar: bool) -> bytes:
        ruta = self._ruta_cache(url, fuente, extension, mutable)
        if ruta.exists() and not self.forzar:
            return ruta.read_bytes()

        reintentos = Retrying(
            stop=stop_after_attempt(self.config.reintentos + 1),
            wait=wait_exponential(multiplier=self.espera_min_s, max=30),
            retry=retry_if_exception_type(_Reintentable),
            reraise=True,
        )
        try:
            contenido = reintentos(self._descargar, url, validar, fuente)
        except (_Reintentable, requests.RequestException) as exc:
            raise ErrorDescarga(f"{url}: {exc}") from exc

        ruta.parent.mkdir(parents=True, exist_ok=True)
        temporal = ruta.with_suffix(ruta.suffix + ".tmp")
        temporal.write_bytes(contenido)
        temporal.replace(ruta)  # escritura atómica: nunca queda un archivo a medias en caché
        return contenido

    def _descargar(self, url: str, validar: bool, fuente: str) -> bytes:
        assert self.limitador is not None
        self.limitador.esperar()
        self.peticiones += 1
        log.info("Descargando %s", url)
        try:
            respuesta = self.sesion.get(url, timeout=self.config.timeout_s)
        except (requests.ConnectionError, requests.Timeout) as exc:
            raise _Reintentable(str(exc)) from exc
        if respuesta.status_code == 429 or respuesta.status_code >= 500:
            raise _Reintentable(f"HTTP {respuesta.status_code}")
        if respuesta.status_code != 200:
            raise ErrorDescarga(f"HTTP {respuesta.status_code}")
        contenido = respuesta.content
        if contenido.lstrip()[:200].lower().startswith((b"<html", b"<!doctype html")):
            # El cortafuegos responde 200 con una página HTML "Request Rejected": no se reintenta ni se cachea
            raise ErrorDescarga(f"PLACSP rechazó la petición (HTML en lugar de datos): {contenido[:120]!r}")
        if validar and url.endswith(".zip"):
            if not contenido.startswith(b"PK"):
                raise _Reintentable("el ZIP descargado no es un ZIP válido")
        elif validar:
            try:
                parsear_feed(contenido, fuente)
            except FeedInvalido as exc:
                raise _Reintentable(f"página inválida o truncada: {exc}") from exc
        return contenido


def url_zip(url_feed: str, anio: int, mes: int) -> str:
    return re.sub(r"\.atom$", f"_{anio:04d}{mes:02d}.zip", url_feed)


def meses_entre(desde: date, hasta: date) -> list[tuple[int, int]]:
    meses: list[tuple[int, int]] = []
    actual = date(desde.year, desde.month, 1)
    while actual <= hasta:
        meses.append((actual.year, actual.month))
        actual = date(actual.year + (actual.month == 12), actual.month % 12 + 1, 1)
    return meses


def ingerir_fuente(
    descargador: Descargador,
    nombre: str,
    fuente: Fuente,
    fecha: date,
    modo: str,
    margen_dias: int,
    zona: str = "Europe/Madrid",
) -> Iterator[FeedParseado]:
    """Todas las páginas necesarias para cubrir `fecha` (con margen) según el modo feed | zip | auto."""
    tz = ZoneInfo(zona)
    desde = fecha - timedelta(days=margen_dias)
    hasta = datetime.combine(desde, datetime.min.time(), tzinfo=tz)
    codigo = codigo_fuente(fuente.url, nombre)

    if modo in ("zip", "auto"):
        max_zip: datetime | None = None
        for anio, mes in meses_entre(desde, fecha):
            for feed in descargador.zip_mensual(fuente.url, codigo, anio, mes):
                fechas = [lic.updated for lic in feed.licitaciones]
                if fechas:
                    max_zip = max([*fechas, *([max_zip] if max_zip else [])])
                yield feed
        if modo == "zip":
            return
        if max_zip is not None:
            hasta = max(hasta, max_zip)  # el feed vivo solo cubre lo posterior al ZIP

    yield from descargador.recorrer_feed(fuente.url, codigo, hasta)


def codigo_fuente(url: str, nombre: str) -> str:
    """'643', '1044' o '1143' a partir de la URL de sindicación; si no, el nombre de la fuente."""
    coincidencia = re.search(r"sindicacion_(\d+)", url)
    return coincidencia.group(1) if coincidencia else nombre
