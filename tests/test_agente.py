"""Extracción hecha por el agente (Claude Code): exportar páginas e importar con la misma validación."""

import json
from datetime import date
from pathlib import Path

import pytest

from licitaciones import agente
from licitaciones.config import cargar_config
from licitaciones.db import guardar_decision, obtener_decisiones, obtener_extraccion, upsert_licitacion
from licitaciones.documents.extract_text import guardar_documento, obtener_paginas
from licitaciones.models import Decision, Documento
from licitaciones.normalize.codice import parsear_feed
from licitaciones.orquestador import Contexto

RAIZ = Path(__file__).resolve().parent
FECHA = date(2026, 11, 19)
GRABADA = json.loads((RAIZ / "fixtures" / "llm" / "extractor_registro_horario.json").read_text(encoding="utf-8"))


@pytest.fixture
def ctx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Contexto:
    monkeypatch.chdir(tmp_path)  # agente/<fecha>/ se resuelve relativo al directorio de trabajo
    cfg = cargar_config(RAIZ.parent / "config.yaml", [f"rutas.base_datos={(tmp_path / 'l.db').as_posix()}"])
    contexto = Contexto(cfg, FECHA, sin_ia=True)
    lic = parsear_feed((RAIZ / "fixtures" / "codice" / "643_ti_menor70k_con_nif.xml").read_bytes(), "643").licitaciones[
        0
    ]
    lic_id = upsert_licitacion(contexto.con, lic).id
    pcap = RAIZ / "fixtures" / "pliegos" / "registro_horario_PCAP.pdf"
    doc_id = guardar_documento(
        contexto.con, Documento(licitacion_id=lic_id, tipo="PCAP", nombre="PCAP.pdf", url="u", ruta_local=pcap)
    )
    obtener_paginas(contexto.con, doc_id, pcap, cfg.documentos)
    motivos = ["anuncio de licitación (DOC_CN) del 19/11/2026", agente.MARCA_SIN_IA]
    guardar_decision(
        contexto.con, Decision(licitacion_id=lic_id, fecha_objetivo=FECHA, estado="incluir", motivos=motivos)
    )
    return contexto


def test_exportar_vuelca_contexto_y_paginas_marcadas(ctx: Contexto, tmp_path: Path) -> None:
    assert agente.exportar(ctx, tmp_path / "export") == {"exportadas": 1}
    texto = next((tmp_path / "export").glob("*.txt")).read_text(encoding="utf-8")
    assert "DUDOSA (clasificar)" in texto and "Expediente: Aplicativo Registro Horario" in texto
    assert "[DOC=PCAP pág=" in texto


def test_importar_valida_citas_y_resuelve_dudosas(ctx: Contexto) -> None:
    carpeta = agente.carpeta_agente(ctx)
    carpeta.mkdir(parents=True)
    (carpeta / "1.json").write_text(json.dumps(GRABADA["datos"], ensure_ascii=False), encoding="utf-8")
    clasificacion = {"1": {"relevante": True, "confianza": 0.9, "motivo": "Aplicativo de control horario"}}
    (carpeta / "clasificacion.json").write_text(json.dumps(clasificacion), encoding="utf-8")

    assert agente.importar(ctx, carpeta) == {"dudosas_incluir": 1, "extracciones": 1}
    extraccion = obtener_extraccion(ctx.con, 1)
    assert extraccion is not None and extraccion.modelo == agente.MODELO_AGENTE
    assert extraccion.no_verificado == []
    decision = obtener_decisiones(ctx.con, FECHA)[0]
    assert decision.estado == "incluir" and agente.MARCA_SIN_IA not in decision.motivos
    assert decision.llm_motivo == "Aplicativo de control horario"


def test_cita_inventada_del_agente_queda_no_verificada(ctx: Contexto) -> None:
    carpeta = agente.carpeta_agente(ctx)
    carpeta.mkdir(parents=True)
    datos = json.loads(json.dumps(GRABADA["datos"]))
    datos["cuanto_pagan"]["forma_pago"] = {
        "valor": "Pago mensual",
        "cita": "Se abonará mensualmente",
        "documento": "PCAP",
        "pagina": 10,
    }
    (carpeta / "1.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    assert agente.importar(ctx, carpeta)["campos_no_verificados"] == 1
    extraccion = obtener_extraccion(ctx.con, 1)
    assert extraccion is not None and extraccion.datos.cuanto_pagan.forma_pago.valor == "No verificado"
