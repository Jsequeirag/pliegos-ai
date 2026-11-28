import sqlite3
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from licitaciones.db import (
    clave_organo,
    conectar,
    get_candidatas,
    guardar_run,
    obtener_licitacion,
    obtener_run,
    upsert_licitacion,
)
from licitaciones.models import ErrorEtapa, Licitacion, Publicacion, Run

MADRID = ZoneInfo("Europe/Madrid")


def lic(**cambios: object) -> Licitacion:
    base: dict[str, object] = {
        "expediente": "2026/0123-TI",
        "expediente_norm": "2026/0123-TI",
        "organo": "Ayuntamiento de Ejemplo",
        "organo_nif": "P1234567A",
        "titulo": "Desarrollo del portal web",
        "enlace": "https://contrataciondelsectorpublico.gob.es/x",
        "id_entry": "https://contrataciondelsectorpublico.gob.es/licitacion/123",
        "fuentes": ["643"],
        "updated": datetime(2026, 11, 24, 10, 0, tzinfo=MADRID),
        "importe_sin_iva": 45000.0,
        "cpv": ["72413000"],
        "publicaciones": [Publicacion(tipo="DOC_CN", fecha=date(2026, 11, 24))],
        "fecha_anuncio_licitacion": date(2026, 11, 24),
        "fecha_fuente": "doc_cn",
    }
    base.update(cambios)
    return Licitacion.model_validate(base)


@pytest.fixture
def con() -> sqlite3.Connection:
    return conectar(":memory:")


def _contar(con: sqlite3.Connection, tabla: str = "licitaciones") -> int:
    return int(con.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0])


# ── Esquema ──────────────────────────────────────────────────────────────────


def test_esquema_crea_todas_las_tablas(tmp_path: Path) -> None:
    ruta = tmp_path / "sub" / "licitaciones.db"
    conectar(ruta).close()
    con = conectar(ruta)  # reabrir no falla (CREATE IF NOT EXISTS)
    tablas = {f[0] for f in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {
        "licitaciones",
        "lotes",
        "decisiones",
        "documentos",
        "doc_paginas",
        "extracciones",
        "runs",
        "llm_cache",
    } <= tablas


# ── Upsert idempotente y dedupe ──────────────────────────────────────────────


def test_upsert_inserta_y_devuelve_id(con: sqlite3.Connection) -> None:
    resultado = upsert_licitacion(con, lic())
    assert resultado.accion == "insertada"
    guardada = obtener_licitacion(con, resultado.id)
    assert guardada is not None
    assert guardada.id == resultado.id
    assert guardada.model_dump(exclude={"id"}) == lic().model_dump(exclude={"id"})


def test_upsert_idempotente(con: sqlite3.Connection) -> None:
    primero = upsert_licitacion(con, lic())
    segundo = upsert_licitacion(con, lic())
    assert segundo.id == primero.id
    assert segundo.accion == "sin_cambios"
    assert _contar(con) == 1


def test_misma_licitacion_en_dos_feeds_se_fusiona(con: sqlite3.Connection) -> None:
    a = upsert_licitacion(con, lic(fuentes=["643"]))
    b = upsert_licitacion(con, lic(fuentes=["1044"]))
    assert a.id == b.id
    assert _contar(con) == 1
    guardada = obtener_licitacion(con, a.id)
    assert guardada is not None and guardada.fuentes == ["1044", "643"]


def test_version_mas_reciente_sustituye(con: sqlite3.Connection) -> None:
    upsert_licitacion(con, lic())
    nueva = lic(updated=datetime(2026, 11, 26, 9, 0, tzinfo=MADRID), titulo="Título corregido", estado="ANUL")
    resultado = upsert_licitacion(con, nueva)
    assert resultado.accion == "actualizada"
    guardada = obtener_licitacion(con, resultado.id)
    assert guardada is not None
    assert guardada.titulo == "Título corregido" and guardada.estado == "ANUL"


def test_version_mas_antigua_no_sustituye_pero_suma_fuente(con: sqlite3.Connection) -> None:
    upsert_licitacion(con, lic(updated=datetime(2026, 11, 26, 9, 0, tzinfo=MADRID), titulo="Nuevo"))
    resultado = upsert_licitacion(con, lic(titulo="Viejo", fuentes=["1044"]))
    guardada = obtener_licitacion(con, resultado.id)
    assert guardada is not None
    assert guardada.titulo == "Nuevo"
    assert guardada.fuentes == ["1044", "643"]


def test_mismo_expediente_otro_organo_son_distintas(con: sqlite3.Connection) -> None:
    upsert_licitacion(con, lic())
    upsert_licitacion(con, lic(organo="Diputación de Otro", organo_nif="P7654321B"))
    assert _contar(con) == 2


def test_sin_nif_deduplica_por_organo_normalizado(con: sqlite3.Connection) -> None:
    upsert_licitacion(con, lic(organo_nif=None, organo="Ayuntamiento de Ejemplo"))
    upsert_licitacion(con, lic(organo_nif=None, organo="  AYUNTAMIENTO  de ejemplo ", fuentes=["1044"]))
    assert _contar(con) == 1


def test_clave_organo_normaliza_nif_y_nombre() -> None:
    assert clave_organo(lic(organo_nif=" p1234567a ")) == clave_organo(lic(organo_nif="P1234567A"))
    assert clave_organo(lic(organo_nif=None, organo="Concello de Vigo")) == clave_organo(
        lic(organo_nif=None, organo="CONCELLO  DE VIGO")
    )
    assert clave_organo(lic(organo_nif=None)) != clave_organo(lic())


def test_lotes_se_guardan_y_se_reemplazan(con: sqlite3.Connection) -> None:
    lotes1 = [{"lote_id": "1", "importe_sin_iva": 30000.0}, {"lote_id": "2", "importe_sin_iva": 40000.0}]
    r = upsert_licitacion(con, lic(lotes=lotes1))
    assert _contar(con, "lotes") == 2
    lotes2 = [{"lote_id": "1", "importe_sin_iva": 30000.0}]
    upsert_licitacion(con, lic(lotes=lotes2, updated=datetime(2026, 11, 27, 9, 0, tzinfo=MADRID)))
    assert _contar(con, "lotes") == 1
    guardada = obtener_licitacion(con, r.id)
    assert guardada is not None and [lt.lote_id for lt in guardada.lotes] == ["1"]


# ── Candidatas del día ───────────────────────────────────────────────────────


def test_candidatas_por_fecha(con: sqlite3.Connection) -> None:
    del_dia = upsert_licitacion(con, lic()).id
    upsert_licitacion(
        con,
        lic(
            expediente_norm="OTRO-23",
            fecha_anuncio_licitacion=date(2026, 11, 23),
            publicaciones=[Publicacion(tipo="DOC_CN", fecha=date(2026, 11, 23))],
            updated=datetime(2026, 11, 23, 9, 0, tzinfo=MADRID),
        ),
    )
    # Anuncio del 23 con rectificación el 24: llega al filtro para que lo mande a Descartes con motivo
    rectificada = upsert_licitacion(
        con,
        lic(
            expediente_norm="RECT-23",
            fecha_anuncio_licitacion=date(2026, 11, 23),
            publicaciones=[
                Publicacion(tipo="DOC_CN", fecha=date(2026, 11, 23)),
                Publicacion(tipo="DOC_CN_RECT", fecha=date(2026, 11, 24)),
            ],
            updated=datetime(2026, 11, 23, 9, 0, tzinfo=MADRID),
        ),
    ).id
    # updated a las 00:30 del 24 en Madrid (23:30 UTC del 23): cuenta como día 24
    madrugada = upsert_licitacion(
        con,
        lic(
            expediente_norm="SIN-FECHA",
            fecha_anuncio_licitacion=None,
            fecha_fuente=None,
            publicaciones=[],
            updated=datetime(2026, 11, 24, 0, 30, tzinfo=MADRID),
        ),
    ).id
    ids = {c.id for c in get_candidatas(con, date(2026, 11, 24))}
    assert ids == {del_dia, rectificada, madrugada}


# ── Runs ─────────────────────────────────────────────────────────────────────


def test_guardar_y_actualizar_run(con: sqlite3.Connection) -> None:
    inicio = datetime(2026, 11, 25, 7, 0, tzinfo=MADRID)
    run_id = guardar_run(con, Run(fecha_objetivo=date(2026, 11, 24), inicio=inicio))
    run = obtener_run(con, run_id)
    assert run is not None and run.fin is None

    final = run.model_copy(
        update={
            "fin": datetime(2026, 11, 25, 7, 20, tzinfo=MADRID),
            "contadores": {"filtrar": {"incluir": 12}},
            "tokens_sonnet": 90000,
            "coste_eur": 0.8,
            "errores": [ErrorEtapa(etapa="docs", mensaje="404")],
        }
    )
    assert guardar_run(con, final) == run_id
    assert _contar(con, "runs") == 1
    assert obtener_run(con, run_id) == final
