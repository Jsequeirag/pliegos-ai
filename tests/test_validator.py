"""Tests del validador de citas sobre el texto real del PCAP del caso ideal (Registro Horario)."""

import copy
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pdfplumber
import pytest

from licitaciones.config import Validador
from licitaciones.extract.validator import NO_VERIFICADO, contrastar, normalizar, validar, verificar_cita
from licitaciones.models import ExtraccionPliegos
from licitaciones.normalize.codice import parsear_feed

FIXTURES = Path(__file__).parent / "fixtures"
CFG = Validador()


def _leer_paginas() -> dict[tuple[str, int], str]:
    paginas: dict[tuple[str, int], str] = {}
    for tipo, nombre in (("PCAP", "registro_horario_PCAP.pdf"), ("PPT", "registro_horario_PPT.pdf")):
        with pdfplumber.open(FIXTURES / "pliegos" / nombre) as pdf:
            for i, pagina in enumerate(pdf.pages, start=1):
                paginas[(tipo, i)] = pagina.extract_text() or ""
    return paginas


PAGINAS = _leer_paginas()
FORMULA = "Porcentaje de baja: Presupuesto de licitación – Precio ofertado/Presupuesto base de licitación."
PUNTOS = "Puntos de cada oferta: 85 x Porcentaje de baja/Máximo porcentaje de baja presentado."
TEMERARIA = "Cuando, concurriendo un solo licitador, sea inferior al presupuesto máximo de licitación en más de 30"


def campo(
    valor: str | None, cita: str | None = None, documento: str | None = "PCAP", pagina: int | None = 8
) -> dict[str, Any]:
    if valor is None:
        return {"valor": None, "cita": None, "documento": None, "pagina": None}
    return {"valor": valor, "cita": cita if cita is not None else valor, "documento": documento, "pagina": pagina}


def importe(valor: float | None, cita: str | None, pagina: int | None = 4) -> dict[str, Any]:
    return {"valor": valor, "cita": cita, "documento": "PCAP" if cita else None, "pagina": pagina if cita else None}


def extraccion(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "es_ti": {"valor": True, "motivo": "Aplicativo de control horario"},
        "que_piden": {
            "resumen": "Servicio de control horario y registro de jornada mediante una solución tecnológica.",
            "objeto": campo(
                "Servicio de control horario y registro de jornada",
                "la contratación de un servicio de control horario y registro de jornada del personal",
                pagina=4,
            ),
        },
        "cuanto_pagan": {
            "importe_sin_iva": importe(None, None),
            "importe_con_iva": importe(
                7099.19, "El presupuesto base de la licitación asciende a la cantidad de 7.099,19 €, IVA incluido."
            ),
            "valor_estimado": importe(11411.10, "asciende a la cantidad de 11.411,10 € sin incluir impuestos"),
            "duracion": campo(None),
            "prorrogas": campo(None),
            "forma_pago": campo(None),
        },
        "baremo": {
            "criterios": [
                {
                    "lote": None,
                    "criterio": "Mejor precio de licitación anual",
                    "tipo": "automatico",
                    "puntos": 85,
                    "como_se_calcula": PUNTOS,
                    "cita": PUNTOS,
                    "documento": "PCAP",
                    "pagina": 8,
                }
            ],
            "formula_precio": campo(FORMULA),
            "baja_temeraria": campo(TEMERARIA, pagina=9),
            "total_puntos": 100,
        },
        "cierre": {"fecha_hora": campo(None), "donde_presentar": campo(None)},
        "observaciones": "",
    }
    for ruta, valor in cambios.items():
        destino = base
        partes = ruta.split("__")
        for parte in partes[:-1]:
            destino = destino[parte]
        destino[partes[-1]] = valor
    return base


def ext(**cambios: Any) -> ExtraccionPliegos:
    return ExtraccionPliegos.model_validate(copy.deepcopy(extraccion(**cambios)))


# ── verificar_cita ───────────────────────────────────────────────────────────


def test_cita_exacta() -> None:
    v = verificar_cita("Se considerarán desproporcionadas o temerarias las ofertas", "PCAP", 9, PAGINAS, CFG)
    assert v.ok and v.pagina == 9 and v.metodo == "exacta"


def test_cita_que_cruza_un_salto_de_linea() -> None:
    # En el PDF la fórmula está partida en dos líneas tras "Presupuesto base de"
    assert "Presupuesto base de\nlicitación" in PAGINAS[("PCAP", 8)]
    v = verificar_cita(FORMULA, "PCAP", 8, PAGINAS, CFG)
    assert v.ok and v.pagina == 8


def test_cita_en_pagina_vecina() -> None:
    v = verificar_cita("Se considerarán desproporcionadas o temerarias las ofertas", "PCAP", 8, PAGINAS, CFG)
    assert v.ok and v.pagina == 9


def test_cita_dos_paginas_mas_alla_no_vale() -> None:
    v = verificar_cita("Se considerarán desproporcionadas o temerarias las ofertas", "PCAP", 7, PAGINAS, CFG)
    assert not v.ok


def test_cita_con_pequenas_diferencias_pasa_por_fuzzy() -> None:
    v = verificar_cita(
        "Se considerarán desproporcionadsa o temerairas las ofertas", "PCAP", 9, PAGINAS, CFG
    )  # erratas de OCR
    assert v.ok and v.metodo == "fuzzy" and v.puntuacion >= 90


def test_cita_inventada_no_se_verifica() -> None:
    v = verificar_cita("La baja temeraria se calcula según el artículo 85 del RGLCAP", "PCAP", 9, PAGINAS, CFG)
    assert not v.ok


def test_documento_equivocado_no_se_verifica() -> None:
    assert not verificar_cita("Se considerarán desproporcionadas o temerarias las ofertas", "PPT", 9, PAGINAS, CFG).ok


def test_normalizar_unifica_guiones_comillas_y_espacios() -> None:
    assert normalizar("Licitación – Precio\n“ofertado”  ×  2") == normalizar('licitacion - precio "ofertado" x 2')


# ── validar ──────────────────────────────────────────────────────────────────


def test_extraccion_correcta_queda_intacta() -> None:
    validada, no_verificado = validar(ext(), PAGINAS, CFG)
    assert no_verificado == []
    assert validada.baremo.formula_precio.valor == FORMULA


def test_cita_inventada_pasa_a_no_verificado() -> None:
    inventada = campo("Pago mensual a 30 días", "El pago se realizará mensualmente a 30 días", pagina=10)
    validada, no_verificado = validar(ext(cuanto_pagan__forma_pago=inventada), PAGINAS, CFG)
    assert validada.cuanto_pagan.forma_pago.valor == NO_VERIFICADO
    assert (
        validada.cuanto_pagan.forma_pago.cita == "El pago se realizará mensualmente a 30 días"
    )  # se conserva para auditar
    assert no_verificado == ["cuanto_pagan.forma_pago"]


def test_formula_parafraseada_con_cita_real_no_se_verifica() -> None:
    # La cita existe, pero el valor no es literal: las fórmulas se copian, nunca se resumen
    parafrasis = campo("Proporcional a la baja respecto al presupuesto", FORMULA)
    validada, no_verificado = validar(ext(baremo__formula_precio=parafrasis), PAGINAS, CFG)
    assert validada.baremo.formula_precio.valor == NO_VERIFICADO
    assert "baremo.formula_precio" in no_verificado


def test_importe_que_no_aparece_en_su_cita_no_se_verifica() -> None:
    malo = importe(5867.10, "El presupuesto base de la licitación asciende a la cantidad de 7.099,19 €, IVA incluido.")
    validada, no_verificado = validar(ext(cuanto_pagan__importe_sin_iva=malo), PAGINAS, CFG)
    assert validada.cuanto_pagan.importe_sin_iva.valor is None
    assert no_verificado == ["cuanto_pagan.importe_sin_iva"]


def test_campo_sin_cita_ni_pagina_no_se_verifica() -> None:
    sin_cita = {"valor": "12 meses", "cita": None, "documento": None, "pagina": None}
    _, no_verificado = validar(ext(cuanto_pagan__duracion=sin_cita), PAGINAS, CFG)
    assert no_verificado == ["cuanto_pagan.duracion"]


def test_criterio_con_cita_inventada() -> None:
    datos = extraccion()
    datos["baremo"]["criterios"][0]["cita"] = "Hasta 90 puntos según fórmula lineal"
    validada, no_verificado = validar(ExtraccionPliegos.model_validate(datos), PAGINAS, CFG)
    assert validada.baremo.criterios[0].como_se_calcula == NO_VERIFICADO
    assert no_verificado == ["baremo.criterios[0]"]


def test_valor_nulo_no_cuenta_como_no_verificado() -> None:
    _, no_verificado = validar(ext(), PAGINAS, CFG)
    assert "cuanto_pagan.duracion" not in no_verificado


# ── contrastar con el XML ────────────────────────────────────────────────────


def _licitacion() -> Any:
    xml = (FIXTURES / "codice" / "643_ti_menor70k_con_nif.xml").read_bytes()
    return parsear_feed(xml, "643").licitaciones[0]


def test_contraste_detecta_discrepancia_de_importe_real() -> None:
    # PCAP: 7.099,19 € IVA incluido; XML TotalAmount 7099.19 (coincide) y sin IVA 4889.25
    lic = _licitacion()
    sin_iva = importe(5867.10, "asciende a la cantidad de 5.867,10 €")  # ficticio, solo para el contraste
    validada = ext(cuanto_pagan__importe_sin_iva=sin_iva)
    discrepancias = contrastar(validada, lic, CFG)
    assert [(d.campo, d.valor_xml, d.valor_pliego) for d in discrepancias] == [("importe_sin_iva", "4889.25", "5867.1")]


def test_contraste_sin_diferencias_mayores_de_un_euro() -> None:
    lic = _licitacion()
    assert contrastar(ext(), lic, CFG) == []  # 7.099,19 y 11.411,10 coinciden con el XML


def test_contraste_de_fecha_de_cierre() -> None:
    lic = _licitacion().model_copy(
        update={"fin_plazo_xml": datetime(2026, 12, 21, 18, 0, tzinfo=ZoneInfo("Europe/Madrid"))}
    )
    distinta = campo("22/12/2026 14:00", "hasta las 14:00 horas del 22/12/2026", pagina=5)
    discrepancias = contrastar(ext(cierre__fecha_hora=distinta), lic, CFG)
    assert [d.campo for d in discrepancias] == ["cierre"]
    igual = campo("21/12/2026 18:00", "21/12/2026 18:00", pagina=5)
    assert contrastar(ext(cierre__fecha_hora=igual), lic, CFG) == []


def test_contraste_de_cierre_ignora_los_segundos() -> None:
    # Caso real 2611MS04: el XML dice 13:00:59 y el pliego 13:00
    lic = _licitacion().model_copy(
        update={"fin_plazo_xml": datetime(2026, 12, 9, 13, 0, 59, tzinfo=ZoneInfo("Europe/Madrid"))}
    )
    igual = campo("09/12/2026 13:00", "09/12/2026 13:00", pagina=5)
    assert contrastar(ext(cierre__fecha_hora=igual), lic, CFG) == []


def test_contraste_ignora_valores_no_verificados() -> None:
    lic = _licitacion()
    no_verificado = {"valor": None, "cita": "x", "documento": "PCAP", "pagina": 4}
    assert contrastar(ext(cuanto_pagan__importe_sin_iva=no_verificado), lic, CFG) == []


@pytest.mark.parametrize("pagina", [0, 99])
def test_pagina_inexistente(pagina: int) -> None:
    assert not verificar_cita("Se considerarán desproporcionadas", "PCAP", pagina, PAGINAS, CFG).ok
