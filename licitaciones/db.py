"""Persistencia SQLite: esquema, upsert con dedupe, candidatas del día y registro de ejecuciones.

Cada licitación se guarda con columnas para consultar y el JSON completo del modelo (`datos`)
para reconstruirla sin pérdidas. Dedupe (S7): UNIQUE(expediente_norm, clave_organo), donde
`clave_organo` es el NIF normalizado o, si falta, el nombre del órgano normalizado.
"""

from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from licitaciones.models import Decision, Extraccion, Licitacion, Run

ZONA_POR_DEFECTO = "Europe/Madrid"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS licitaciones (
    id INTEGER PRIMARY KEY,
    expediente_norm TEXT NOT NULL,
    clave_organo TEXT NOT NULL,
    expediente TEXT NOT NULL,
    organo TEXT NOT NULL,
    organo_nif TEXT,
    titulo TEXT NOT NULL,
    estado TEXT,
    updated TEXT NOT NULL,
    updated_dia TEXT NOT NULL,
    fecha_anuncio_licitacion TEXT,
    fecha_fuente TEXT,
    importe_sin_iva REAL,
    valor_estimado REAL,
    fuentes TEXT NOT NULL,
    datos TEXT NOT NULL,
    UNIQUE (expediente_norm, clave_organo)
);
CREATE INDEX IF NOT EXISTS ix_licitaciones_fecha ON licitaciones (fecha_anuncio_licitacion);
CREATE INDEX IF NOT EXISTS ix_licitaciones_updated_dia ON licitaciones (updated_dia);

CREATE TABLE IF NOT EXISTS lotes (
    licitacion_id INTEGER NOT NULL REFERENCES licitaciones (id) ON DELETE CASCADE,
    lote_id TEXT NOT NULL,
    nombre TEXT,
    importe_sin_iva REAL,
    importe_con_iva REAL,
    cpv TEXT NOT NULL,
    PRIMARY KEY (licitacion_id, lote_id)
);

CREATE TABLE IF NOT EXISTS decisiones (
    id INTEGER PRIMARY KEY,
    licitacion_id INTEGER NOT NULL REFERENCES licitaciones (id) ON DELETE CASCADE,
    fecha_objetivo TEXT NOT NULL,
    estado TEXT NOT NULL,
    motivos TEXT NOT NULL,
    llm_confianza REAL,
    llm_motivo TEXT,
    por_lote INTEGER NOT NULL DEFAULT 0,
    lotes_incluidos TEXT NOT NULL,
    senal_ti INTEGER NOT NULL DEFAULT 0,
    UNIQUE (licitacion_id, fecha_objetivo)
);

CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY,
    licitacion_id INTEGER NOT NULL REFERENCES licitaciones (id) ON DELETE CASCADE,
    tipo TEXT NOT NULL,
    nombre TEXT NOT NULL,
    url TEXT NOT NULL,
    sha1 TEXT,
    ruta_local TEXT,
    mime TEXT,
    paginas INTEGER,
    estado TEXT NOT NULL,
    error TEXT,
    UNIQUE (licitacion_id, url)
);

CREATE TABLE IF NOT EXISTS doc_paginas (
    documento_id INTEGER NOT NULL REFERENCES documentos (id) ON DELETE CASCADE,
    pagina INTEGER NOT NULL,
    texto TEXT NOT NULL,
    metodo TEXT NOT NULL,
    chars INTEGER NOT NULL,
    PRIMARY KEY (documento_id, pagina)
);

CREATE TABLE IF NOT EXISTS extracciones (
    licitacion_id INTEGER PRIMARY KEY REFERENCES licitaciones (id) ON DELETE CASCADE,
    datos TEXT NOT NULL,
    modelo TEXT NOT NULL,
    tokens_in INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL,
    coste_eur REAL NOT NULL,
    no_verificado TEXT NOT NULL,
    discrepancias TEXT NOT NULL,
    excluida_por_pliego INTEGER NOT NULL DEFAULT 0,
    creado TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    fecha_objetivo TEXT NOT NULL,
    inicio TEXT NOT NULL,
    fin TEXT,
    contadores TEXT NOT NULL,
    tokens_haiku INTEGER NOT NULL,
    tokens_sonnet INTEGER NOT NULL,
    coste_eur REAL NOT NULL,
    errores TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS llm_cache (
    hash TEXT PRIMARY KEY,
    modelo TEXT NOT NULL,
    respuesta_json TEXT NOT NULL,
    tokens_in INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL,
    creado TEXT NOT NULL
);
"""


def conectar(ruta: Path | str) -> sqlite3.Connection:
    """Abre (o crea) la base de datos y asegura el esquema. Acepta ":memory:" para tests."""
    if str(ruta) != ":memory:":
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(ruta))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    if str(ruta) != ":memory:":
        con.execute("PRAGMA journal_mode = WAL")  # miles de upserts por ejecución: WAL evita un fsync por fila
        con.execute("PRAGMA synchronous = NORMAL")
    con.executescript(ESQUEMA)
    return con


# ── Dedupe ───────────────────────────────────────────────────────────────────


def _normalizar_texto(texto: str) -> str:
    """Mayúsculas, sin tildes y con espacios colapsados."""
    sin_tildes = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin_tildes).strip().upper()


def clave_organo(lic: Licitacion) -> str:
    """NIF normalizado; si falta, el nombre del órgano normalizado (regla de integridad)."""
    if lic.organo_nif and lic.organo_nif.strip():
        return "NIF:" + re.sub(r"[\s.\-]", "", lic.organo_nif).upper()
    return "ORG:" + _normalizar_texto(lic.organo)


# ── Licitaciones ─────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ResultadoUpsert:
    id: int
    accion: Literal["insertada", "actualizada", "sin_cambios"]


def _columnas(lic: Licitacion, zona: str) -> dict[str, object]:
    return {
        "expediente_norm": lic.expediente_norm,
        "clave_organo": clave_organo(lic),
        "expediente": lic.expediente,
        "organo": lic.organo,
        "organo_nif": lic.organo_nif,
        "titulo": lic.titulo,
        "estado": lic.estado,
        "updated": lic.updated.isoformat(),
        "updated_dia": lic.updated.astimezone(ZoneInfo(zona)).date().isoformat(),
        "fecha_anuncio_licitacion": (
            lic.fecha_anuncio_licitacion.isoformat() if lic.fecha_anuncio_licitacion else None
        ),
        "fecha_fuente": lic.fecha_fuente,
        "importe_sin_iva": lic.importe_sin_iva,
        "valor_estimado": lic.valor_estimado,
        "fuentes": json.dumps(lic.fuentes),
        "datos": lic.model_dump_json(exclude={"id"}),
    }


def _guardar_lotes(con: sqlite3.Connection, licitacion_id: int, lic: Licitacion) -> None:
    con.execute("DELETE FROM lotes WHERE licitacion_id = ?", (licitacion_id,))
    con.executemany(
        "INSERT INTO lotes (licitacion_id, lote_id, nombre, importe_sin_iva, importe_con_iva, cpv)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        [
            (licitacion_id, lt.lote_id, lt.nombre, lt.importe_sin_iva, lt.importe_con_iva, json.dumps(lt.cpv))
            for lt in lic.lotes
        ],
    )


def _desde_fila(fila: sqlite3.Row) -> Licitacion:
    return Licitacion.model_validate_json(fila["datos"]).model_copy(update={"id": fila["id"]})


def upsert_licitacion(con: sqlite3.Connection, lic: Licitacion, zona: str = ZONA_POR_DEFECTO) -> ResultadoUpsert:
    """Inserta o fusiona por (expediente_norm, clave_organo).

    Se queda la versión con `updated` más reciente (en empate, la entrante) y siempre se unen las
    `fuentes`. Repetir la misma entrada no cambia nada (idempotente).
    """
    fila = con.execute(
        "SELECT id, datos FROM licitaciones WHERE expediente_norm = ? AND clave_organo = ?",
        (lic.expediente_norm, clave_organo(lic)),
    ).fetchone()

    with con:
        if fila is None:
            cols = _columnas(lic, zona)
            cursor = con.execute(
                f"INSERT INTO licitaciones ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
                tuple(cols.values()),
            )
            nuevo_id = cursor.lastrowid
            assert nuevo_id is not None
            _guardar_lotes(con, nuevo_id, lic)
            return ResultadoUpsert(nuevo_id, "insertada")

        existente = _desde_fila(fila)
        fuentes = sorted(set(existente.fuentes) | set(lic.fuentes))
        base = lic if lic.updated >= existente.updated else existente
        fusionada = base.model_copy(update={"id": existente.id, "fuentes": fuentes})
        if fusionada == existente:
            return ResultadoUpsert(fila["id"], "sin_cambios")

        cols = _columnas(fusionada, zona)
        con.execute(
            f"UPDATE licitaciones SET {', '.join(f'{c} = ?' for c in cols)} WHERE id = ?",
            (*cols.values(), fila["id"]),
        )
        _guardar_lotes(con, fila["id"], fusionada)
        return ResultadoUpsert(fila["id"], "actualizada")


def obtener_licitacion(con: sqlite3.Connection, licitacion_id: int) -> Licitacion | None:
    fila = con.execute("SELECT id, datos FROM licitaciones WHERE id = ?", (licitacion_id,)).fetchone()
    return _desde_fila(fila) if fila else None


def get_candidatas(con: sqlite3.Connection, fecha: date) -> list[Licitacion]:
    """Licitaciones con algo publicado el día `fecha` (Europe/Madrid), para que decida el filtro.

    Entra la que tiene el anuncio de licitación ese día, cualquier publicación ese día (p. ej. una
    rectificación, que el filtro manda a Descartes con su motivo) o `updated` ese día.
    """
    dia = fecha.isoformat()
    filas = con.execute(
        """
        SELECT l.id, l.datos FROM licitaciones AS l
        WHERE l.fecha_anuncio_licitacion = :dia
           OR l.updated_dia = :dia
           OR EXISTS (
               SELECT 1 FROM json_each(l.datos, '$.publicaciones') AS p
               WHERE json_extract(p.value, '$.fecha') = :dia
           )
        ORDER BY l.id
        """,
        {"dia": dia},
    ).fetchall()
    return [_desde_fila(f) for f in filas]


# ── Decisiones ───────────────────────────────────────────────────────────────


def guardar_decision(con: sqlite3.Connection, decision: Decision) -> None:
    """Upsert por (licitacion_id, fecha_objetivo): repetir la fecha no duplica filas."""
    if decision.licitacion_id is None:
        raise ValueError("la decisión necesita licitacion_id")
    with con:
        con.execute(
            """
            INSERT INTO decisiones (licitacion_id, fecha_objetivo, estado, motivos, llm_confianza, llm_motivo,
                                    por_lote, lotes_incluidos, senal_ti)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT (licitacion_id, fecha_objetivo) DO UPDATE SET
                estado = excluded.estado, motivos = excluded.motivos, llm_confianza = excluded.llm_confianza,
                llm_motivo = excluded.llm_motivo, por_lote = excluded.por_lote,
                lotes_incluidos = excluded.lotes_incluidos, senal_ti = excluded.senal_ti
            """,
            (
                decision.licitacion_id,
                decision.fecha_objetivo.isoformat(),
                decision.estado,
                json.dumps(decision.motivos, ensure_ascii=False),
                decision.llm_confianza,
                decision.llm_motivo,
                int(decision.por_lote),
                json.dumps(decision.lotes_incluidos),
                int(decision.senal_ti),
            ),
        )


def obtener_decisiones(con: sqlite3.Connection, fecha: date) -> list[Decision]:
    filas = con.execute(
        "SELECT * FROM decisiones WHERE fecha_objetivo = ? ORDER BY licitacion_id", (fecha.isoformat(),)
    ).fetchall()
    return [
        Decision.model_validate(
            {
                "licitacion_id": f["licitacion_id"],
                "fecha_objetivo": f["fecha_objetivo"],
                "estado": f["estado"],
                "motivos": json.loads(f["motivos"]),
                "llm_confianza": f["llm_confianza"],
                "llm_motivo": f["llm_motivo"],
                "por_lote": bool(f["por_lote"]),
                "lotes_incluidos": json.loads(f["lotes_incluidos"]),
                "senal_ti": bool(f["senal_ti"]),
            }
        )
        for f in filas
    ]


# ── Extracciones ─────────────────────────────────────────────────────────────


def guardar_extraccion(con: sqlite3.Connection, ext: Extraccion) -> None:
    """Una extracción por licitación (upsert)."""
    datos = ext.model_dump(mode="json")
    with con:
        con.execute(
            """
            INSERT OR REPLACE INTO extracciones (licitacion_id, datos, modelo, tokens_in, tokens_out, coste_eur,
                                                 no_verificado, discrepancias, excluida_por_pliego, creado)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ext.licitacion_id,
                json.dumps(datos["datos"], ensure_ascii=False),
                ext.modelo,
                ext.tokens_in,
                ext.tokens_out,
                ext.coste_eur,
                json.dumps(datos["no_verificado"], ensure_ascii=False),
                json.dumps(datos["discrepancias"], ensure_ascii=False),
                int(ext.excluida_por_pliego),
                datos["creado"],
            ),
        )


def obtener_extraccion(con: sqlite3.Connection, licitacion_id: int) -> Extraccion | None:
    fila = con.execute("SELECT * FROM extracciones WHERE licitacion_id = ?", (licitacion_id,)).fetchone()
    if fila is None:
        return None
    return Extraccion.model_validate(
        {
            **dict(fila),
            "datos": json.loads(fila["datos"]),
            "no_verificado": json.loads(fila["no_verificado"]),
            "discrepancias": json.loads(fila["discrepancias"]),
            "excluida_por_pliego": bool(fila["excluida_por_pliego"]),
        }
    )


# ── Runs ─────────────────────────────────────────────────────────────────────


def guardar_run(con: sqlite3.Connection, run: Run) -> int:
    """Inserta el run (si no tiene id) o lo actualiza. Devuelve su id."""
    datos = run.model_dump(mode="json")
    valores = (
        datos["fecha_objetivo"],
        datos["inicio"],
        datos["fin"],
        json.dumps(datos["contadores"]),
        datos["tokens_haiku"],
        datos["tokens_sonnet"],
        datos["coste_eur"],
        json.dumps(datos["errores"], ensure_ascii=False),
    )
    with con:
        if run.id is None:
            cursor = con.execute(
                "INSERT INTO runs (fecha_objetivo, inicio, fin, contadores, tokens_haiku, tokens_sonnet,"
                " coste_eur, errores) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                valores,
            )
            assert cursor.lastrowid is not None
            return cursor.lastrowid
        con.execute(
            "UPDATE runs SET fecha_objetivo = ?, inicio = ?, fin = ?, contadores = ?, tokens_haiku = ?,"
            " tokens_sonnet = ?, coste_eur = ?, errores = ? WHERE id = ?",
            (*valores, run.id),
        )
        return run.id


def obtener_run(con: sqlite3.Connection, run_id: int) -> Run | None:
    fila = con.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if fila is None:
        return None
    return Run.model_validate(
        {
            **dict(fila),
            "contadores": json.loads(fila["contadores"]),
            "errores": json.loads(fila["errores"]),
        }
    )
