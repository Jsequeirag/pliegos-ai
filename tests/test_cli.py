from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from licitaciones.cli import PASOS, ayer_madrid, construir_plan, crear_parser, formatear_plan, main
from licitaciones.config import cargar_config

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config.yaml"


def test_ayer_usa_hora_de_madrid_no_utc() -> None:
    # 23:30 UTC del 24/11 = 00:30 del 25/11 en Madrid → ayer es el 24/11
    assert ayer_madrid(datetime(2026, 11, 24, 23, 30, tzinfo=UTC)) == date(2026, 11, 24)
    # 22:30 UTC del 24/11 = 23:30 del 24/11 en Madrid → ayer es el 23/11
    assert ayer_madrid(datetime(2026, 11, 24, 22, 30, tzinfo=UTC)) == date(2026, 11, 23)


def test_plan_con_fecha_y_un_paso() -> None:
    args = crear_parser().parse_args(["--fecha", "2026-11-24", "--paso", "ingest"])
    plan = construir_plan(args, cargar_config(CONFIG))
    assert plan.fecha == date(2026, 11, 24)
    assert plan.pasos == ("ingest",)
    assert plan.sin_ia is False and plan.forzar is False


def test_sin_paso_ejecuta_todas_las_etapas_en_orden() -> None:
    args = crear_parser().parse_args(["--fecha", "2026-11-24"])
    plan = construir_plan(args, cargar_config(CONFIG))
    assert plan.pasos == PASOS == ("ingest", "filtrar", "docs", "extraer", "informe", "web")


def test_sin_fecha_es_ayer_en_madrid() -> None:
    args = crear_parser().parse_args([])
    ahora = datetime(2026, 11, 25, 10, 0, tzinfo=UTC)
    assert construir_plan(args, cargar_config(CONFIG), ahora).fecha == date(2026, 11, 24)


@pytest.mark.parametrize("argv", [["--fecha", "24/11/2026"], ["--paso", "normalizar"], ["--modo", "ftp"]])
def test_argumentos_invalidos_fallan(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        crear_parser().parse_args(argv)
    assert exc.value.code == 2


def test_formato_plan_marca_pasos_sin_ia_e_incluye_supuestos() -> None:
    config = cargar_config(CONFIG)
    args = crear_parser().parse_args(["--fecha", "2026-11-24", "--sin-ia"])
    texto = formatear_plan(construir_plan(args, config), config)
    assert "fecha 2026-11-24" in texto
    assert "filtrar" in texto and "[sin llamadas a IA]" in texto
    assert "S11:" in texto


def test_main_modo_y_set_sobrescriben_config(capsys: pytest.CaptureFixture[str]) -> None:
    codigo = main(
        ["--fecha", "2026-11-24", "--paso", "ingest", "--modo", "feed", "--config", str(CONFIG),
         "--set", "filtro.importe_max=50000", "--solo-plan"]
    )  # fmt: skip
    salida = capsys.readouterr().out
    assert codigo == 0
    assert "modo de ingesta: feed" in salida
    assert "50.000" in salida


def test_main_config_invalida_sale_con_error(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--config", str(CONFIG), "--set", "filtro.no_existe=1", "--solo-plan"])
    assert exc.value.code == 2
    assert "configuración inválida" in capsys.readouterr().err
