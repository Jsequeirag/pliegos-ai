import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from pydantic import BaseModel, ValidationError

from licitaciones.models import (
    Campo,
    CriterioXml,
    Decision,
    Discrepancia,
    DocPagina,
    Documento,
    ErrorEtapa,
    Extraccion,
    ExtraccionPliegos,
    Importe,
    Licitacion,
    LlmCache,
    Lote,
    Publicacion,
    Run,
)

MADRID = ZoneInfo("Europe/Madrid")
CONTRATO = Path(__file__).resolve().parent.parent / "specs" / "contracts" / "extraccion.schema.json"


def _campo(valor: str | None, pagina: int | None = 3) -> dict[str, Any]:
    return {"valor": valor, "cita": valor, "documento": "PCAP" if valor else None, "pagina": pagina if valor else None}


def _importe(valor: float | None) -> dict[str, Any]:
    return {"valor": valor, "cita": f"{valor} euros" if valor else None, "documento": "PCAP", "pagina": 2}


def extraccion_ejemplo() -> dict[str, Any]:
    return {
        "es_ti": {"valor": True, "motivo": "Desarrollo de un portal web"},
        "que_piden": {"resumen": "Desarrollo y mantenimiento del portal.", "objeto": _campo("Desarrollo del portal")},
        "cuanto_pagan": {
            "importe_sin_iva": _importe(45000.0),
            "importe_con_iva": _importe(54450.0),
            "valor_estimado": _importe(None),
            "duracion": _campo("12 meses"),
            "prorrogas": _campo(None),
            "forma_pago": _campo("Mensual, previa factura"),
        },
        "baremo": {
            "criterios": [
                {
                    "lote": None,
                    "criterio": "Precio",
                    "tipo": "automatico",
                    "puntos": 60,
                    "como_se_calcula": "P = 60 × (Ofmin / Of)",
                    "cita": "P = 60 x (Ofmin / Of)",
                    "documento": "PCAP",
                    "pagina": 14,
                }
            ],
            "formula_precio": _campo("P = 60 × (Ofmin / Of)"),
            "baja_temeraria": _campo("Art. 85 RGLCAP"),
            "total_puntos": 100,
        },
        "cierre": {"fecha_hora": _campo("10/12/2026 23:59"), "donde_presentar": _campo("PLACSP")},
        "observaciones": "",
    }


def licitacion_ejemplo() -> Licitacion:
    return Licitacion(
        id=1,
        expediente="2026/ 0123-TI",
        expediente_norm="2026/0123-TI",
        organo="Ayuntamiento de Ejemplo",
        organo_nif="P1234567A",
        dependencia="Entidades Locales > Ejemplo",
        titulo="Desarrollo del portal web municipal",
        enlace="https://contrataciondelsectorpublico.gob.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=x",
        id_entry="https://contrataciondelsectorpublico.gob.es/licitacion/123",
        fuentes=["643"],
        updated=datetime(2026, 11, 24, 10, 30, tzinfo=MADRID),
        estado="PUB",
        tipo_contrato="2",
        procedimiento="1",
        importe_sin_iva=45000.0,
        importe_con_iva=54450.0,
        valor_estimado=50000.0,
        importe_fuente="presupuesto_sin_iva",
        cpv=["72413000", "72212000"],
        duracion_xml="12 MON",
        prorroga_xml=None,
        fin_plazo_xml=datetime(2026, 12, 10, 23, 59, tzinfo=MADRID),
        presentacion_xml="1",
        publicaciones=[Publicacion(tipo="DOC_CN", fecha=date(2026, 11, 24), medio="Perfil del contratante")],
        fecha_anuncio_licitacion=date(2026, 11, 24),
        fecha_fuente="doc_cn",
        criterios_xml=[CriterioXml(descripcion="Precio", tipo="1", puntos=60)],
        lotes=[Lote(lote_id="1", nombre="Portal", importe_sin_iva=45000.0, cpv=["72413000"])],
    )


def ejemplos() -> list[BaseModel]:
    ahora = datetime(2026, 11, 25, 7, 0, tzinfo=MADRID)
    return [
        licitacion_ejemplo(),
        Decision(
            licitacion_id=1,
            fecha_objetivo=date(2026, 11, 24),
            estado="incluir",
            motivos=["CPV 72413000", "importe 45000 < 70000"],
            llm_confianza=0.9,
            llm_motivo="Portal web",
            por_lote=True,
            lotes_incluidos=["1"],
        ),
        Documento(
            id=7,
            licitacion_id=1,
            tipo="PCAP",
            nombre="PCAP.pdf",
            url="https://example.org/pcap.pdf",
            sha1="a" * 40,
            ruta_local=Path("data/docs/2026_0123-TI/aaaa.pdf"),
            mime="application/pdf",
            paginas=30,
        ),
        DocPagina(documento_id=7, pagina=14, texto="  Criterios de adjudicación  ", metodo="pdfplumber"),
        Extraccion(
            licitacion_id=1,
            datos=ExtraccionPliegos.model_validate(extraccion_ejemplo()),
            modelo="claude-sonnet-5-5",
            tokens_in=12000,
            tokens_out=1500,
            coste_eur=0.05,
            no_verificado=["cuanto_pagan.forma_pago"],
            discrepancias=[Discrepancia(campo="importe_sin_iva", valor_xml="45000", valor_pliego="45500")],
            creado=ahora,
        ),
        Run(
            id=1,
            fecha_objetivo=date(2026, 11, 24),
            inicio=ahora,
            fin=ahora,
            contadores={"filtrar": {"incluir": 12, "descartar": 340, "dudoso": 5}},
            tokens_haiku=3000,
            tokens_sonnet=90000,
            coste_eur=0.8,
            errores=[ErrorEtapa(etapa="docs", mensaje="404", referencia="2026/0123-TI")],
        ),
        LlmCache(hash="f" * 64, modelo="claude-haiku-5-5", respuesta_json='{"relevante": true}', creado=ahora),
    ]


@pytest.mark.parametrize("modelo", ejemplos(), ids=lambda m: type(m).__name__)
def test_ida_y_vuelta_json(modelo: BaseModel) -> None:
    clase = type(modelo)
    recuperado = clase.model_validate_json(modelo.model_dump_json())
    assert recuperado == modelo


def test_fechas_conservan_zona_horaria() -> None:
    lic = licitacion_ejemplo()
    recuperado = Licitacion.model_validate_json(lic.model_dump_json())
    assert recuperado.updated.utcoffset() == lic.updated.utcoffset()
    assert recuperado.updated == datetime(2026, 11, 24, 9, 30, tzinfo=UTC)


def test_fecha_sin_zona_horaria_falla() -> None:
    datos = licitacion_ejemplo().model_dump()
    datos["updated"] = datetime(2026, 11, 24, 10, 30)
    with pytest.raises(ValidationError):
        Licitacion.model_validate(datos)


def test_campo_extra_falla() -> None:
    with pytest.raises(ValidationError):
        Decision(fecha_objetivo=date(2026, 11, 24), estado="incluir", motivo="typo")  # type: ignore[call-arg]


def test_docpagina_calcula_chars_sin_espacios_extremos() -> None:
    pagina = DocPagina(pagina=1, texto="  hola  ", metodo="ocr")
    assert pagina.chars == 4


def test_extraccion_rechaza_documento_fuera_del_enum() -> None:
    with pytest.raises(ValidationError):
        Campo(valor="x", cita="x", documento="BOE", pagina=1)  # type: ignore[arg-type]
    assert Importe(valor=None, cita=None, documento=None, pagina=None).valor is None


# ── Alineación con contracts/extraccion.schema.json ──────────────────────────


def _estructura(esquema: dict[str, Any], defs: dict[str, Any]) -> Any:
    """Reduce un JSON Schema a su árbol de propiedades (nombres y requeridos), resolviendo $ref."""
    if "$ref" in esquema:
        return _estructura(defs[esquema["$ref"].split("/")[-1]], defs)
    if "anyOf" in esquema:
        objetos = [o for o in esquema["anyOf"] if "$ref" in o or o.get("type") in ("object", "array")]
        if len(objetos) == 1:
            return _estructura(objetos[0], defs)
    if esquema.get("type") == "array" and "items" in esquema:
        return [_estructura(esquema["items"], defs)]
    if "properties" in esquema:
        return {
            "requeridos": sorted(esquema.get("required", [])),
            "props": {k: _estructura(v, defs) for k, v in esquema["properties"].items()},
        }
    return "hoja"


def test_modelo_coincide_con_el_contrato() -> None:
    contrato = json.loads(CONTRATO.read_text(encoding="utf-8"))
    generado = ExtraccionPliegos.model_json_schema()
    assert _estructura(generado, generado.get("$defs", {})) == _estructura(contrato, contrato["$defs"])


def test_ejemplo_valido_del_contrato_se_acepta() -> None:
    datos = extraccion_ejemplo()
    assert ExtraccionPliegos.model_validate(datos).model_dump(mode="json") == json.loads(json.dumps(datos))
