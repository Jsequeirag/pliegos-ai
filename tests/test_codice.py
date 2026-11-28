"""Tests del parser CODICE sobre entradas reales de PLACSP (tests/fixtures/codice/README.md)."""

from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from lxml import etree

from licitaciones.models import Licitacion, Publicacion
from licitaciones.normalize.codice import FeedInvalido, normalizar_expediente, parsear_feed

MADRID = ZoneInfo("Europe/Madrid")
CODICE = Path(__file__).parent / "fixtures" / "codice"
ATOM = "http://www.w3.org/2005/Atom"
PLACE_EXT = "urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonAggregateComponents-2"


def leer(nombre: str) -> bytes:
    return (CODICE / nombre).read_bytes()


def una(nombre: str, fuente: str | None = None) -> Licitacion:
    feed = parsear_feed(leer(nombre), fuente or nombre.split("_")[0])
    assert len(feed.licitaciones) == 1
    return feed.licitaciones[0]


def sin_avisos(nombre: str, quitar: set[str] | None = None) -> bytes:
    """Fixture real con `ValidNoticeInfo` eliminados (todos o los de ciertos tipos), para probar los fallbacks de S1."""
    raiz = etree.fromstring(leer(nombre))
    for aviso in list(raiz.iter(f"{{{PLACE_EXT}}}ValidNoticeInfo")):
        tipo = next((h.text for h in aviso if etree.QName(h).localname == "NoticeTypeCode"), None)
        if quitar is None or tipo in quitar:
            aviso.getparent().remove(aviso)
    return etree.tostring(raiz, xml_declaration=True, encoding="UTF-8")


# ── Expediente normalizado ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("SER/2026/0000006733", "SER/2026/0000006733"),
        ("Aplicativo Registro Horario", "APLICATIVOREGISTROHORARIO"),
        ("2026/ 0123-ti", "2026/0123-TI"),
        ("  exp//2026--01  ", "EXP/2026-01"),
        ("8086_276841C", "8086_276841C"),
    ],
)
def test_normalizar_expediente(entrada: str, esperado: str) -> None:
    assert normalizar_expediente(entrada) == esperado


# ── Caso ideal (643, TI < 70k, con NIF) ──────────────────────────────────────


def test_caso_ideal_campos_basicos() -> None:
    lic = una("643_ti_menor70k_con_nif.xml")
    assert lic.expediente == "Aplicativo Registro Horario"
    assert lic.expediente_norm == "APLICATIVOREGISTROHORARIO"
    assert lic.organo == "Dirección General de Enajenación de Materiales Ferroviarios, S.A., SME, MP."
    assert lic.organo_nif == "A78041332"
    assert lic.dependencia == "Enajenación de Materiales Ferroviarios, S.A., SME, MP."
    assert lic.titulo.startswith("Este contrato tiene por objeto establecer las condiciones técnicas")
    assert lic.id_entry == "https://contrataciondelestado.es/sindicacion/licitacionesPerfilContratante/20957454"
    assert lic.enlace.startswith("https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion")
    assert lic.fuentes == ["643"]
    assert lic.updated == datetime(2026, 11, 27, 14, 56, 31, 3000, tzinfo=MADRID)
    assert lic.estado == "PUB"
    assert lic.tipo_contrato == "2"
    assert lic.procedimiento == "9"


def test_caso_ideal_importes_cpv_y_plazos() -> None:
    lic = una("643_ti_menor70k_con_nif.xml")
    assert lic.importe_sin_iva == 4889.25
    assert lic.importe_con_iva == 7099.19
    assert lic.valor_estimado == 11411.1
    assert lic.importe_fuente == "presupuesto_sin_iva"
    assert lic.cpv == ["72416000", "35125200", "72212450"]
    assert lic.duracion_xml == "90 DAY"
    assert lic.prorroga_xml is not None and lic.prorroga_xml.startswith("La duración inicial del contrato será de 12")
    assert lic.fin_plazo_xml == datetime(2026, 12, 21, 18, 0, tzinfo=MADRID)
    assert lic.presentacion_xml == "1"
    assert lic.lotes == []


def test_caso_ideal_criterios_xml() -> None:
    criterios = una("643_ti_menor70k_con_nif.xml").criterios_xml
    assert [(c.tipo, c.descripcion, c.puntos, c.lote) for c in criterios] == [
        ("SUBJ", "Funcionalidad del aplicativo e integración.", 0.15, None),
        ("OBJ", "PRECIO", 0.85, None),
    ]


def test_publicaciones_se_aplanan_por_tipo_medio_y_fecha() -> None:
    lic = una("643_ti_menor70k_con_nif.xml")
    perfil = "Perfil del contratante"
    assert lic.publicaciones == [
        Publicacion(tipo="DOC_CD", fecha=date(2026, 11, 19), medio=perfil),
        Publicacion(tipo="DOC_CD", fecha=date(2026, 11, 26), medio=perfil),
        Publicacion(tipo="DOC_CD", fecha=date(2026, 11, 27), medio=perfil),
        Publicacion(tipo="DOC_CN", fecha=date(2026, 11, 19), medio=perfil),
        Publicacion(tipo="DOC_CN", fecha=date(2026, 11, 27), medio=perfil),
    ]


# ── S1: fecha de anuncio = primera DOC_CN; las posteriores son rectificaciones ──


@pytest.mark.parametrize(
    ("fixture", "fecha"),
    [
        ("643_ti_menor70k_con_nif.xml", date(2026, 11, 19)),  # DOC_CN 19/11 y 27/11
        ("643_ti_rectificada_boe.xml", date(2026, 2, 26)),  # perfil 26/02 y 05/05, BOE 03/03 y 08/05
        ("1044_ti_rectificada_tres_doc_cn.xml", date(2026, 10, 18)),  # 18/10, 17/11, 27/11 y DOUE 19/10
        ("643_ti_con_lotes.xml", date(2026, 6, 30)),
        ("643_falso_positivo_licencia.xml", date(2026, 11, 24)),
        ("1044_anulada.xml", date(2026, 11, 12)),
        ("1044_autonomica_ti_menor70k.xml", date(2026, 11, 19)),  # mismo día en dos medios
    ],
)
def test_fecha_anuncio_es_la_primera_doc_cn(fixture: str, fecha: date) -> None:
    lic = una(fixture)
    assert lic.fecha_anuncio_licitacion == fecha
    assert lic.fecha_fuente == "doc_cn"


def test_rectificacion_conserva_todas_las_doc_cn() -> None:
    lic = una("1044_ti_rectificada_tres_doc_cn.xml")
    doc_cn = [(p.fecha, p.medio) for p in lic.publicaciones if p.tipo == "DOC_CN"]
    assert doc_cn == [
        (date(2026, 10, 18), "Perfil del contratante"),
        (date(2026, 11, 17), "Perfil del contratante"),
        (date(2026, 11, 27), "Perfil del contratante"),
        (date(2026, 10, 19), "DOUE"),
    ]


def test_solo_anuncio_previo_no_tiene_fecha_de_anuncio() -> None:
    lic = una("1044_solo_anuncio_previo.xml")
    assert lic.publicaciones == [Publicacion(tipo="DOC_PIN", fecha=date(2026, 6, 4), medio="Perfil del contratante")]
    assert lic.fecha_anuncio_licitacion is None
    assert lic.fecha_fuente is None


def test_sin_doc_cn_usa_doc_cd_como_aproximada() -> None:
    feed = parsear_feed(sin_avisos("643_ti_menor70k_con_nif.xml", quitar={"DOC_CN"}), "643")
    lic = feed.licitaciones[0]
    assert lic.fecha_anuncio_licitacion == date(2026, 11, 19)
    assert lic.fecha_fuente == "aproximada"


def test_sin_publicaciones_usa_updated_en_madrid_como_aproximada() -> None:
    lic = parsear_feed(sin_avisos("643_ti_menor70k_con_nif.xml"), "643").licitaciones[0]
    assert lic.publicaciones == []
    assert lic.fecha_anuncio_licitacion == date(2026, 11, 27)
    assert lic.fecha_fuente == "aproximada"


def test_anulacion_y_adjudicacion_no_sirven_de_fallback() -> None:
    lic = parsear_feed(sin_avisos("643_ti_rectificada_boe.xml", quitar={"DOC_CN", "DOC_CD"}), "643").licitaciones[0]
    assert {p.tipo for p in lic.publicaciones} == {"DOC_CAN_ADJ", "DOC_FORM"}
    assert lic.fecha_anuncio_licitacion is None


# ── Órgano: NIF solo del schemeName="NIF" ────────────────────────────────────


def test_nif_se_elige_por_scheme_aunque_dir3_vaya_primero() -> None:
    lic = una("643_ti_dir3_antes_que_nif_mayor70k.xml")
    assert lic.organo_nif == "P1203200I"
    assert lic.organo == "Junta de Gobierno del Ayuntamiento de Borriana"
    assert lic.dependencia == "Borriana"


def test_autonomica_sin_nif() -> None:
    lic = una("1044_autonomica_ti_menor70k.xml")
    assert lic.organo_nif is None  # solo ID_OC_PLAT
    assert lic.organo == "Organismo Autónomo Mercantil Boletín Oficial de la Comunidad de Madrid"
    assert lic.fuentes == ["1044"]
    assert lic.enlace.startswith("https://contratos-publicos.comunidad.madrid/")
    assert lic.importe_sin_iva == 32432.7
    assert lic.importe_con_iva is None
    assert lic.duracion_xml == "36 MON"
    assert lic.fin_plazo_xml == datetime(2026, 11, 27, 23, 59, tzinfo=MADRID)


# ── Lotes (S3) ───────────────────────────────────────────────────────────────


def test_lotes_con_importes_y_cpv() -> None:
    lic = una("643_ti_con_lotes.xml")
    assert [(lt.lote_id, lt.importe_sin_iva, lt.importe_con_iva, lt.cpv) for lt in lic.lotes] == [
        ("1", 28847.7, 30869.1, ["72200000", "72600000"]),
        ("2", 118580.4, 126874.8, ["72200000", "72600000"]),
    ]
    assert lic.lotes[0].nombre == "Mantenimiento de Sistema de Información Residuos"
    assert lic.importe_sin_iva == 147428.1
    assert lic.organo_nif == "S3511001D"
    assert lic.duracion_xml == "1 ANN"
    assert lic.prorroga_xml is not None and lic.prorroga_xml.startswith("Lote 1: 3 años adicionales")


def test_cpv_incluye_los_de_los_lotes_sin_repetir() -> None:
    assert una("643_ti_con_lotes.xml").cpv == ["72200000", "72600000"]


def test_criterios_de_lotes_llevan_su_lote() -> None:
    criterios = una("643_ti_con_lotes.xml").criterios_xml
    assert len(criterios) == 20
    assert {c.lote for c in criterios} == {"1", "2"}
    precio = [c for c in criterios if c.descripcion.startswith("J. Precio")]
    assert [(c.lote, c.puntos, c.tipo) for c in precio] == [("1", 45.0, "OBJ"), ("2", 45.0, "OBJ")]


# ── Estados y otros casos ────────────────────────────────────────────────────


def test_anulada() -> None:
    lic = una("1044_anulada.xml")
    assert lic.estado == "ANUL"
    assert Publicacion(tipo="ANUL_CN", fecha=date(2026, 11, 28), medio="Perfil del contratante") in lic.publicaciones
    assert lic.fin_plazo_xml is None
    assert lic.importe_fuente == "presupuesto_sin_iva"


def test_duracion_por_fechas_si_no_hay_medida() -> None:
    lic = una("643_falso_positivo_licencia.xml")
    assert lic.duracion_xml == "2026-12-05/2027-02-21"
    assert lic.tipo_contrato == "50"
    assert lic.cpv == ["55410000"]


def test_importe_fuente_valor_estimado_si_falta_presupuesto() -> None:
    raiz = etree.fromstring(leer("643_ti_menor70k_con_nif.xml"))
    for e in list(raiz.iter()):
        if isinstance(e.tag, str) and etree.QName(e).localname == "TaxExclusiveAmount":
            e.getparent().remove(e)
    lic = parsear_feed(etree.tostring(raiz), "643").licitaciones[0]
    assert lic.importe_sin_iva is None
    assert lic.valor_estimado == 11411.1
    assert lic.importe_fuente == "valor_estimado"


# ── Feed: tombstones, siguiente página, feed truncado ────────────────────────


def test_tombstone() -> None:
    feed = parsear_feed(leer("1044_tombstone.xml"), "1044")
    assert feed.licitaciones == []
    assert len(feed.eliminadas) == 1
    eliminada = feed.eliminadas[0]
    assert eliminada.id_entry == "https://contrataciondelestado.es/sindicacion/PlataformasAgregadasSinMenores/8769493"
    assert eliminada.cuando == datetime(2026, 11, 28, 0, 0, 1, 861000, tzinfo=MADRID)
    assert eliminada.motivo == "CERRADA"


def test_enlace_siguiente_pagina() -> None:
    raiz = etree.fromstring(leer("643_ti_menor70k_con_nif.xml"))
    raiz.insert(
        0, etree.Element(f"{{{ATOM}}}link", href="https://contrataciondelestado.es/x_20261127.atom", rel="next")
    )
    assert parsear_feed(etree.tostring(raiz), "643").siguiente == "https://contrataciondelestado.es/x_20261127.atom"
    assert parsear_feed(leer("643_ti_menor70k_con_nif.xml"), "643").siguiente is None


def test_feed_truncado_lanza_feed_invalido() -> None:
    contenido = leer("643_ti_con_lotes.xml")
    with pytest.raises(FeedInvalido):
        parsear_feed(contenido[: len(contenido) // 2], "643")


def test_varias_entradas_en_un_feed() -> None:
    raiz = etree.fromstring(leer("643_ti_menor70k_con_nif.xml"))
    for nombre in ("643_ti_con_lotes.xml", "643_falso_positivo_licencia.xml"):
        otra = etree.fromstring(leer(nombre))
        raiz.extend(e for e in otra if etree.QName(e).localname == "entry")
    feed = parsear_feed(etree.tostring(raiz), "643")
    assert [lic.expediente for lic in feed.licitaciones] == [
        "Aplicativo Registro Horario",
        "SER/2026/0000006733",
        "1216/2026",
    ]
