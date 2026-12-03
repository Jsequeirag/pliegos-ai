"""Tests de los entregables (JSON, Excel, Markdown) con el fixture de ejemplo."""

import os
from pathlib import Path

import pytest
from openpyxl import load_workbook

from licitaciones.models import Campo, FichaResultado, Importe, ResultadoDia
from licitaciones.report import bloques, excel, markdown
from licitaciones.report.resultado import contar_leidas, guardar_json, leer_json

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


# ── Datos del pliego y del anuncio combinados ────────────────────────────────


def _con(resultado: ResultadoDia, **cambios: object) -> FichaResultado:
    """Primera ficha del ejemplo con campos de la extracción cambiados («bloque__campo»)."""
    ficha = resultado.licitaciones[0].model_copy(deep=True)
    assert ficha.extraccion is not None
    for ruta, valor in cambios.items():
        bloque, campo = ruta.split("__")
        setattr(getattr(ficha.extraccion, bloque), campo, valor)
    return ficha


def _fila(ficha: FichaResultado) -> dict[str, object]:
    return dict(zip(excel.COLUMNAS_RESUMEN, excel.fila_resumen(ficha), strict=True))


def test_importe_del_pliego_y_si_falta_el_del_anuncio(resultado: ResultadoDia) -> None:
    con_iva = Importe(valor=34099.93, cita="34.099,93", documento="PCAP", pagina=2)
    ficha = _con(resultado, cuanto_pagan__importe_con_iva=con_iva).model_copy(update={"importe_con_iva": None})
    fila = _fila(ficha)
    assert fila["importe_con_iva"] == 34099.93  # solo está en el pliego
    assert fila["importe_sin_iva"] == 4889.25  # el pliego no lo da: anuncio


def test_si_pliego_y_anuncio_difieren_manda_el_pliego(resultado: ResultadoDia) -> None:
    # Caso real PcPG/2026/829652: el anuncio da como «sin IVA» la cifra con IVA
    sin_iva = Importe(valor=24000.0, cita="24.000,00 €", documento="PCAP", pagina=3)
    ficha = _con(resultado, cuanto_pagan__importe_sin_iva=sin_iva).model_copy(update={"importe_sin_iva": 29040.0})
    assert _fila(ficha)["importe_sin_iva"] == 24000.0


def test_importe_no_verificado_no_se_sustituye_en_silencio(resultado: ResultadoDia) -> None:
    ficha = resultado.licitaciones[0].model_copy(deep=True)
    ficha = ficha.model_copy(update={"no_verificado": ["cuanto_pagan.importe_sin_iva"], "importe_sin_iva": 4889.25})
    assert _fila(ficha)["importe_sin_iva"] == 4889.25  # dato oficial del anuncio, listado en no_verificado
    assert "cuanto_pagan.importe_sin_iva" in str(_fila(ficha)["no_verificado"])


def test_cierre_relativo_muestra_la_fecha_exacta_del_anuncio(resultado: ResultadoDia) -> None:
    relativo = Campo(valor="15 días naturales desde la publicación", cita="15 días", documento="PCAP", pagina=5)
    ficha = _con(resultado, cierre__fecha_hora=relativo)
    esperado = "21/12/2026 18:00 (anuncio) · pliego: 15 días naturales desde la publicación"
    assert _fila(ficha)["cierre_fecha_hora"] == esperado
    dia = resultado.model_copy(update={"licitaciones": [ficha]})
    assert esperado in markdown.renderizar(dia)


def test_cierre_exacto_del_pliego_se_deja_igual(resultado: ResultadoDia) -> None:
    exacto = Campo(valor="21/12/2026 18:00", cita="21/12/2026 18:00", documento="PCAP", pagina=5)
    assert _fila(_con(resultado, cierre__fecha_hora=exacto))["cierre_fecha_hora"] == "21/12/2026 18:00"


def test_formula_que_no_es_texto_remite_al_baremo(resultado: ResultadoDia) -> None:
    vacio = Campo(valor=None, cita=None, documento=None, pagina=None)
    fila = _fila(_con(resultado, baremo__formula_precio=vacio))
    assert fila["formula_precio"] == bloques.FORMULA_EN_BAREMO


def test_sin_baremo_no_se_remite_a_nada(resultado: ResultadoDia) -> None:
    vacio = Campo(valor=None, cita=None, documento=None, pagina=None)
    fila = _fila(_con(resultado, baremo__formula_precio=vacio, baremo__criterios=[]))
    assert fila["formula_precio"] is None


def test_pliegos_leidos_no_cuenta_las_excluidas(resultado: ResultadoDia) -> None:
    leida = resultado.licitaciones[0]
    excluida = leida.model_copy(update={"excluida_por_pliego": True})
    assert contar_leidas([leida, excluida, resultado.licitaciones[1]]) == 1
