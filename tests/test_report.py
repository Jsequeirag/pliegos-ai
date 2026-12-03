"""Tests de los entregables (JSON, Excel, Markdown) con el fixture de ejemplo."""

import os
from pathlib import Path

import pytest
from openpyxl import load_workbook

from licitaciones.models import ResultadoDia
from licitaciones.report import excel, markdown
from licitaciones.report.resultado import guardar_json, leer_json

FIXTURES = Path(__file__).parent / "fixtures"
EJEMPLO = FIXTURES / "resultado_ejemplo.json"
SNAPSHOT = FIXTURES / "informe_ejemplo.md"


@pytest.fixture
def resultado() -> ResultadoDia:
    return leer_json(EJEMPLO)


# ── T044 / T042: JSON ────────────────────────────────────────────────────────


def test_fixture_de_ejemplo_valida_y_esta_marcado(resultado: ResultadoDia) -> None:
    assert resultado.es_ejemplo is True
    assert len(resultado.licitaciones) == 2
    assert all(f.expediente.startswith("EJEMPLO-") for f in resultado.licitaciones)


def test_json_ida_y_vuelta(resultado: ResultadoDia, tmp_path: Path) -> None:
    ruta = guardar_json(resultado, tmp_path)
    assert ruta.name == f"resultado_{resultado.fecha.isoformat()}.json"
    assert leer_json(ruta) == resultado


# ── T040: Excel ──────────────────────────────────────────────────────────────


def test_excel_hojas_y_columnas(resultado: ResultadoDia, tmp_path: Path) -> None:
    ruta = excel.escribir(resultado, tmp_path / "r.xlsx")
    libro = load_workbook(ruta)
    assert libro.sheetnames == ["Resumen", "Baremos", "Descartes", "Supuestos"]
    resumen = libro["Resumen"]
    assert [c.value for c in resumen[1]] == excel.COLUMNAS_RESUMEN
    assert resumen.max_row == 3 and resumen.auto_filter.ref == "A1:U3"
    fila = {k: c.value for k, c in zip(excel.COLUMNAS_RESUMEN, resumen[2], strict=True)}
    assert fila["formula_precio"].startswith("Porcentaje de baja")
    assert fila["forma_pago"] == "No verificado" and fila["no_verificado"] == "cuanto_pagan.forma_pago"
    fila2 = {k: c.value for k, c in zip(excel.COLUMNAS_RESUMEN, resumen[3], strict=True)}
    assert fila2["que_piden"] == excel.PENDIENTE  # sin pliegos leídos
    assert fila2["duracion"] == "36 MON (anuncio)"  # respaldo del XML, marcado


def test_excel_baremos_descartes_y_supuestos(resultado: ResultadoDia, tmp_path: Path) -> None:
    libro = load_workbook(excel.escribir(resultado, tmp_path / "r.xlsx"))
    baremos = list(libro["Baremos"].iter_rows(min_row=2, values_only=True))
    assert baremos[0][2] == "Mejor precio de licitación anual" and baremos[0][4] == 85
    assert len(libro["Descartes"]["A"]) == 2
    supuestos = {r[0]: r[1] for r in libro["Supuestos"].iter_rows(min_row=2, values_only=True)}
    assert set(supuestos) >= {f"S{i}" for i in range(1, 12)} | {"Incluidas", "Coste IA (€)"}


# ── T041: Markdown (snapshot) ────────────────────────────────────────────────


def test_markdown_snapshot(resultado: ResultadoDia) -> None:
    texto = markdown.renderizar(resultado)
    if os.environ.get("ACTUALIZAR_SNAPSHOTS") or not SNAPSHOT.exists():
        SNAPSHOT.write_text(texto, encoding="utf-8")
    assert texto == SNAPSHOT.read_text(encoding="utf-8")


def test_markdown_contenido_clave(resultado: ResultadoDia) -> None:
    texto = markdown.renderizar(resultado)
    assert texto.startswith("# Licitaciones de web, software e IA publicadas el 19/11/2026")
    assert "**Datos de ejemplo**" in texto
    assert "Porcentaje de baja: Presupuesto de licitación" in texto
    assert "No verificado: cuanto_pagan.forma_pago" in texto
    assert "_Pliegos pendientes de lectura._" in texto
    assert "- **S11**:" in texto
