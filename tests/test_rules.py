"""Tests del filtro por reglas sobre entradas reales (tests/fixtures/codice/).

Los casos de idioma, importe o negativas parten de un fixture real y cambian solo el campo a probar.
"""

from datetime import date
from pathlib import Path

import pytest

from licitaciones.config import Filtro, cargar_config
from licitaciones.filter.rules import evaluar
from licitaciones.models import Licitacion, Lote
from licitaciones.normalize.codice import parsear_feed

CODICE = Path(__file__).parent / "fixtures" / "codice"
FILTRO = cargar_config(Path(__file__).resolve().parent.parent / "config.yaml").filtro


def fixture(nombre: str) -> Licitacion:
    lic = parsear_feed((CODICE / nombre).read_bytes(), nombre.split("_")[0]).licitaciones[0]
    return lic.model_copy(update={"id": 1})


IDEAL = "643_ti_menor70k_con_nif.xml"  # TI, 4.889 €, DOC_CN 19/11 y 27/11


def evaluar_ideal(fecha: date = date(2026, 11, 19), filtro: Filtro = FILTRO, **cambios: object) -> object:
    return evaluar(fixture(IDEAL).model_copy(update=cambios), fecha, filtro)


# ── Casos reales completos ───────────────────────────────────────────────────


def test_caso_ideal_se_incluye_con_motivos() -> None:
    d = evaluar(fixture(IDEAL), date(2026, 11, 19), FILTRO)
    assert d.estado == "incluir"
    assert d.licitacion_id == 1 and d.fecha_objetivo == date(2026, 11, 19)
    texto = " | ".join(d.motivos)
    assert "DOC_CN" in texto and "4.889,25" in texto and "72416000" in texto
    assert d.senal_ti is True


def test_autonomica_ti_menor70k_se_incluye() -> None:
    d = evaluar(fixture("1044_autonomica_ti_menor70k.xml"), date(2026, 11, 19), FILTRO)
    assert d.estado == "incluir"


def test_otro_dia_se_descarta_por_fecha() -> None:
    d = evaluar(fixture(IDEAL), date(2026, 11, 24), FILTRO)
    assert d.estado == "descartar"
    assert any("fecha" in m for m in d.motivos)


# ── S1: fecha DOC_CN y rectificaciones ───────────────────────────────────────


def test_rectificacion_del_dia_con_anuncio_anterior_va_a_descartes() -> None:
    # Anuncio el 18/10 y rectificaciones el 17/11 y 27/11: el 17/11 solo hay rectificación
    d = evaluar(fixture("1044_ti_rectificada_tres_doc_cn.xml"), date(2026, 11, 17), FILTRO)
    assert d.estado == "descartar"
    assert any("rectificación" in m and "18/10/2026" in m for m in d.motivos)
    assert d.senal_ti is True  # CPV 48000000: aparece en Descartes relevantes


def test_rectificacion_del_caso_ideal() -> None:
    d = evaluar(fixture(IDEAL), date(2026, 11, 27), FILTRO)
    assert d.estado == "descartar" and any("rectificación" in m for m in d.motivos)


def test_solo_anuncio_previo_va_a_descartes() -> None:
    d = evaluar(fixture("1044_solo_anuncio_previo.xml"), date(2026, 6, 4), FILTRO)
    assert d.estado == "descartar"
    assert any("anuncio previo" in m for m in d.motivos)
    assert d.senal_ti is True


def test_fecha_aproximada_entra_con_aviso() -> None:
    d = evaluar_ideal(fecha_fuente="aproximada")
    assert d.estado == "incluir"
    assert any("aproximada" in m for m in d.motivos)


def test_solo_doc_cn_descarta_las_aproximadas() -> None:
    filtro = FILTRO.model_copy(update={"fecha_tipo": "solo_doc_cn"})
    d = evaluar_ideal(filtro=filtro, fecha_fuente="aproximada")
    assert d.estado == "descartar"


# ── S6: anuladas ─────────────────────────────────────────────────────────────


def test_anulada_se_descarta() -> None:
    d = evaluar(fixture("1044_anulada.xml"), date(2026, 11, 12), FILTRO)
    assert d.estado == "descartar"
    assert any("anulada" in m for m in d.motivos)


def test_anulada_se_incluye_si_no_se_excluyen() -> None:
    filtro = FILTRO.model_copy(update={"excluir_anuladas": False})
    d = evaluar_ideal(filtro=filtro, estado="ANUL")
    assert d.estado == "incluir"


# ── S2/S11: importe sin IVA, valor estimado ──────────────────────────────────


def test_importe_igual_al_maximo_se_descarta() -> None:
    d = evaluar_ideal(importe_sin_iva=70000.0)
    assert d.estado == "descartar" and any("importe" in m for m in d.motivos)


def test_mayor_70k_con_senal_ti_va_a_descartes_relevantes() -> None:
    d = evaluar(fixture("643_ti_dir3_antes_que_nif_mayor70k.xml"), date(2026, 11, 28), FILTRO)
    assert d.estado == "descartar"
    assert any("752.000" in m for m in d.motivos)
    assert d.senal_ti is True


def test_sin_presupuesto_usa_valor_estimado_y_lo_dice() -> None:
    d = evaluar_ideal(importe_sin_iva=None, importe_fuente="valor_estimado")
    assert d.estado == "incluir"
    assert any("valor estimado" in m for m in d.motivos)


def test_supera_sin_iva_pero_valor_estimado_menor_lo_anota_s11() -> None:
    d = evaluar_ideal(importe_sin_iva=80000.0, valor_estimado=60000.0)
    assert d.estado == "descartar"
    assert any("valor estimado" in m and "60.000" in m for m in d.motivos)


def test_sin_ningun_importe_se_incluye_con_aviso() -> None:
    d = evaluar_ideal(importe_sin_iva=None, valor_estimado=None, importe_fuente=None)
    assert d.estado == "incluir"
    assert any("sin importe" in m for m in d.motivos)


def test_campo_importe_valor_estimado() -> None:
    filtro = FILTRO.model_copy(update={"campo_importe": "valor_estimado"})
    d = evaluar_ideal(filtro=filtro, importe_sin_iva=1000.0, valor_estimado=90000.0)
    assert d.estado == "descartar"


# ── S3: lotes ────────────────────────────────────────────────────────────────


def test_total_mayor_pero_lote_ti_menor_entra_por_lote() -> None:
    d = evaluar(fixture("643_ti_con_lotes.xml"), date(2026, 6, 30), FILTRO)
    assert d.estado == "incluir"
    assert d.por_lote is True
    assert d.lotes_incluidos == ["1"]  # 28.847,70 €; el lote 2 son 118.580,40 €
    assert any("lote" in m for m in d.motivos)


def test_sin_permitir_lotes_se_descarta() -> None:
    filtro = FILTRO.model_copy(update={"permitir_lotes": False})
    d = evaluar(fixture("643_ti_con_lotes.xml"), date(2026, 6, 30), filtro)
    assert d.estado == "descartar"


def test_lote_barato_no_ti_no_cuenta() -> None:
    lic = fixture("643_ti_con_lotes.xml")
    lotes = [Lote(lote_id="1", nombre="Limpieza de oficinas", importe_sin_iva=20000.0, cpv=["90910000"]), lic.lotes[1]]
    d = evaluar(lic.model_copy(update={"lotes": lotes}), date(2026, 6, 30), FILTRO)
    assert d.estado == "descartar"


# ── S5: temática (CPV, keywords es/ca/eu/gl, hardware, negativas) ────────────


def _sin_cpv_ti(titulo: str, cpv: list[str] | None = None) -> object:
    return evaluar_ideal(titulo=titulo, cpv=cpv or ["79000000"])


def test_cpv_48_se_incluye() -> None:
    d = evaluar_ideal(cpv=["48000000"], titulo="Suministro")
    assert d.estado == "incluir" and any("48000000" in m for m in d.motivos)


@pytest.mark.parametrize(
    ("titulo", "idioma"),
    [
        ("Desarrollo de la nueva página web del Ayuntamiento", "es"),
        ("Contractació del manteniment del programari de gestió", "ca"),
        ("Udalaren web gunea berritzeko zerbitzua", "eu"),
        ("Servizo de desenvolvemento web do Concello", "gl"),
        ("Implantación de un sistema de inteligencia artificial", "es"),
    ],
)
def test_keyword_ti_sin_cpv_ti_es_dudoso(titulo: str, idioma: str) -> None:
    d = _sin_cpv_ti(titulo)
    assert d.estado == "dudoso", idioma
    assert d.senal_ti is True
    assert any("palabra clave" in m for m in d.motivos)


@pytest.mark.parametrize(
    "titulo",
    [
        # Título real del 24/11/2026 (exp. 2026-02): su pliego pide desarrollar y mantener la web corporativa
        "Contratación del servicio integral de comunicación, difusión y gestión del entorno digital de Mobility Lab",
        "Servei de comunicació i gestió de l'entorn digital del museu",
        "Servizo de xestión da contorna dixital do concello",
        "Fundazioaren ingurune digitala kudeatzeko zerbitzua",
        "Mantenimiento de la web municipal",
    ],
)
def test_entorno_digital_o_web_en_el_titulo_es_dudoso(titulo: str) -> None:
    assert _sin_cpv_ti(titulo).estado == "dudoso"


def test_keyword_admite_plural_y_mayusculas_sin_tildes() -> None:
    assert _sin_cpv_ti("MANTENIMIENTO DE APLICACIONES INFORMÁTICAS").estado == "dudoso"


def test_keyword_no_casa_dentro_de_otra_palabra() -> None:
    # "saas" no debe casar en "casaas"; "web" sí al inicio de palabra
    assert _sin_cpv_ti("Reparación de casaas rurales").estado == "descartar"


def test_hardware_con_keyword_es_dudoso() -> None:
    d = _sin_cpv_ti("Suministro de ordenadores y software ofimático", cpv=["30213000"])
    assert d.estado == "dudoso"
    assert any("hardware" in m for m in d.motivos)


def test_hardware_sin_keyword_se_descarta_con_senal_ti() -> None:
    d = _sin_cpv_ti("Suministro de ordenadores portátiles", cpv=["30213000"])
    assert d.estado == "descartar" and d.senal_ti is True


def test_cpv_ambiguo_con_keyword_es_dudoso() -> None:
    assert _sin_cpv_ti("Plataforma de formación online", cpv=["79342200"]).estado == "dudoso"


def test_falso_positivo_licencia_dominio_publico_se_descarta() -> None:
    d = evaluar(fixture("643_falso_positivo_licencia.xml"), date(2026, 11, 24), FILTRO)
    assert d.estado == "descartar"
    assert d.senal_ti is False


def test_keyword_negativa_gana_a_keyword_ti_sin_cpv() -> None:
    d = _sin_cpv_ti("Alquiler de plataforma elevadora")
    assert d.estado == "descartar"
    assert any("negativa" in m for m in d.motivos)


def test_sin_cpv_ni_keyword_se_descarta() -> None:
    d = _sin_cpv_ti("Servicio de limpieza de edificios", cpv=["90910000"])
    assert d.estado == "descartar" and d.senal_ti is False


def test_keyword_en_nombre_de_lote_cuenta() -> None:
    lotes = [Lote(lote_id="1", nombre="Lote 1: desarrollo de software a medida", importe_sin_iva=1000.0)]
    assert _sin_cpv_ti("Servicios varios").estado == "descartar"
    d = evaluar_ideal(titulo="Servicios varios", cpv=["79000000"], lotes=lotes)
    assert d.estado == "dudoso"


# ── S9: tipo de contrato ─────────────────────────────────────────────────────


def test_tipos_contrato_vacio_admite_todos() -> None:
    assert evaluar_ideal(tipo_contrato="1").estado == "incluir"


def test_tipos_contrato_filtra_si_se_configura() -> None:
    filtro = FILTRO.model_copy(update={"tipos_contrato": ["2"]})
    assert evaluar_ideal(filtro=filtro, tipo_contrato="1").estado == "descartar"
    assert evaluar_ideal(filtro=filtro, tipo_contrato="2").estado == "incluir"


# ── Ajustes de la revisión del 24/11 (T028) ──────────────────────────────────


def test_negativa_en_plural() -> None:
    d = _sin_cpv_ti("Alquiler de plataformas elevadoras en régimen de alquiler sin conductor")
    assert d.estado == "descartar" and any("negativa" in m for m in d.motivos)


def test_keyword_multipalabra_en_plural() -> None:
    assert _sin_cpv_ti("Mantenimiento de las páginas webs municipales").estado == "dudoso"


def test_cpv_no_ti_megafonia_no_cuenta_como_software() -> None:
    d = _sin_cpv_ti("Suministro e instalación del sistema de megafonía", cpv=["48952000"])
    assert d.estado == "descartar" and d.senal_ti is True
    assert any("hardware" in m for m in d.motivos)


def test_cpv_no_ti_con_keyword_es_dudoso() -> None:
    assert _sin_cpv_ti("Línea de internet y firewall con software de gestión", cpv=["72411000"]).estado == "dudoso"


def test_descarte_por_otro_dia_no_es_relevante() -> None:
    d = evaluar(fixture(IDEAL), date(2026, 11, 24), FILTRO)
    assert d.estado == "descartar" and d.senal_ti is False


def test_descarte_por_importe_si_es_relevante() -> None:
    assert evaluar_ideal(importe_sin_iva=90000.0).senal_ti is True
