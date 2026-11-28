from datetime import date, datetime
from zoneinfo import ZoneInfo

from licitaciones.cli import crear_parser
from licitaciones.db import conectar, guardar_run
from licitaciones.models import ErrorEtapa, Run
from licitaciones.report.runs import formatear_runs

MADRID = ZoneInfo("Europe/Madrid")


def test_informe_runs_muestra_duracion_tokens_coste_y_errores() -> None:
    con = conectar(":memory:")
    guardar_run(
        con,
        Run(
            fecha_objetivo=date(2026, 11, 24),
            inicio=datetime(2026, 11, 25, 7, 0, tzinfo=MADRID),
            fin=datetime(2026, 11, 25, 7, 4, 20, tzinfo=MADRID),
            contadores={"ingest": {"insertada": 10}, "filtrar": {"incluidas": 2}},
            tokens_haiku=1200,
            tokens_sonnet=45000,
            coste_eur=0.1234,
            errores=[ErrorEtapa(etapa="docs", mensaje="404")],
        ),
    )
    texto = formatear_runs(con, date(2026, 11, 24))
    assert "260 s" in texto and "ingest,filtrar" in texto
    assert "1200/45000" in texto and "0.1234" in texto
    assert texto.splitlines()[2].rstrip().endswith("1")  # un error
    assert "Coste total de la fecha: 0.1234 €" in texto


def test_sin_runs() -> None:
    assert "Sin ejecuciones" in formatear_runs(conectar(":memory:"), date(2026, 11, 24))


def test_paso_informe_runs_admitido_en_la_cli() -> None:
    assert crear_parser().parse_args(["--paso", "informe-runs"]).paso == "informe-runs"
