"""Tests de la publicación de datos para la web (paso web) y de la generación de tipos TS."""

import json
from pathlib import Path

import pytest

from licitaciones.publish.tipos_ts import generar_ts
from licitaciones.publish.web_data import DatosDeEjemplo, publicar, regenerar_indice
from licitaciones.report.resultado import leer_json

EJEMPLO = Path(__file__).parent / "fixtures" / "resultado_ejemplo.json"


def _salida_real(tmp_path: Path, fecha: str = "2026-11-19") -> Path:
    """Un resultado 'real' derivado del fixture (es_ejemplo=false), solo dentro del directorio temporal."""
    datos = json.loads(EJEMPLO.read_text(encoding="utf-8"))
    datos["es_ejemplo"] = False
    datos["fecha"] = fecha
    salida = tmp_path / "output"
    salida.mkdir(exist_ok=True)
    (salida / f"resultado_{fecha}.json").write_text(json.dumps(datos), encoding="utf-8")
    (salida / f"resultado_{fecha}.xlsx").write_bytes(b"PK excel")
    return salida


def test_publicar_copia_json_excel_y_genera_indice(tmp_path: Path) -> None:
    salida = _salida_real(tmp_path)
    web = tmp_path / "public" / "data"
    indice = publicar(leer_json(salida / "resultado_2026-11-19.json").fecha, salida, web)
    assert (web / "2026-11-19" / "resultado.json").exists()
    assert (web / "2026-11-19" / "resultado.xlsx").read_bytes() == b"PK excel"
    entradas = json.loads(indice.read_text(encoding="utf-8"))
    assert entradas == [
        {
            "fecha": "2026-11-19",
            "generado": "2026-11-28T12:00:00+01:00",
            "incluidas": 2,
            "descartes": 1,
            "con_pliegos_leidos": 1,
            "es_ejemplo": False,
        }
    ]


def test_indice_ordenado_de_mas_reciente_a_mas_antiguo(tmp_path: Path) -> None:
    web = tmp_path / "public" / "data"
    for fecha in ("2026-11-19", "2026-11-24", "2026-11-20"):
        salida = _salida_real(tmp_path, fecha)
        publicar(leer_json(salida / f"resultado_{fecha}.json").fecha, salida, web)
    fechas = [e["fecha"] for e in json.loads((web / "index.json").read_text(encoding="utf-8"))]
    assert fechas == ["2026-11-24", "2026-11-20", "2026-11-19"]


def test_nunca_publica_datos_de_ejemplo(tmp_path: Path) -> None:
    salida = tmp_path / "output"
    salida.mkdir()
    (salida / "resultado_2026-11-19.json").write_text(EJEMPLO.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(DatosDeEjemplo):
        publicar(leer_json(EJEMPLO).fecha, salida, tmp_path / "web")
    assert not (tmp_path / "web").exists()


def test_indice_vacio_sin_datos(tmp_path: Path) -> None:
    indice = regenerar_indice(tmp_path / "web")
    assert json.loads(indice.read_text(encoding="utf-8")) == []


def test_tipos_ts_estan_al_dia() -> None:
    generado = generar_ts()
    actual = (Path(__file__).resolve().parent.parent / "lib" / "types.ts").read_text(encoding="utf-8")
    assert actual.replace("\r\n", "\n") == generado, "lib/types.ts desactualizado: ejecuta `python tasks.py tipos`"
    assert "export interface ResultadoDia" in generado and "export interface Campo" in generado
