from pathlib import Path

import pytest
from pydantic import ValidationError

from licitaciones.config import cargar_config, parsear_overrides

RAIZ = Path(__file__).resolve().parent.parent


def test_valores_por_defecto_sin_yaml(tmp_path: Path) -> None:
    config = cargar_config(tmp_path / "no_existe.yaml")
    assert config.filtro.importe_max == 70_000
    assert config.filtro.campo_importe == "presupuesto_sin_iva"
    assert config.filtro.cpv_prefijos == ["72", "48"]
    assert config.zona_horaria == "Europe/Madrid"
    assert config.fuentes["menores"].solo_conteo is True


def test_config_yaml_del_repo_carga_y_trae_keywords() -> None:
    config = cargar_config(RAIZ / "config.yaml")
    assert config.filtro.importe_max == 70_000
    assert set(config.filtro.keywords) == {"es", "ca", "eu", "gl"}
    assert config.llm.modelo_extractor == "claude-sonnet-5-5"
    assert config.ingesta.modo == "auto"


def test_override_cli_gana_al_yaml() -> None:
    config = cargar_config(
        RAIZ / "config.yaml",
        ["filtro.importe_max=50000", "filtro.permitir_lotes=false", "ingesta.modo=feed"],
    )
    assert config.filtro.importe_max == 50_000
    assert config.filtro.permitir_lotes is False
    assert config.ingesta.modo == "feed"
    # Lo no sobrescrito se conserva del YAML
    assert config.filtro.cpv_prefijos == ["72", "48"]


def test_yaml_parcial_conserva_defaults(tmp_path: Path) -> None:
    ruta = tmp_path / "config.yaml"
    ruta.write_text("filtro:\n  importe_max: 40000\n", encoding="utf-8")
    config = cargar_config(ruta)
    assert config.filtro.importe_max == 40_000
    assert config.filtro.excluir_anuladas is True
    assert config.documentos.ocr_min_caracteres == 50


def test_clave_desconocida_falla() -> None:
    with pytest.raises(ValidationError):
        cargar_config(None, ["filtro.importe_maximo=1"])


def test_valor_invalido_falla() -> None:
    with pytest.raises(ValidationError):
        cargar_config(None, ["ingesta.modo=ftp"])


def test_override_mal_formado_falla() -> None:
    with pytest.raises(ValueError):
        parsear_overrides(["filtro.importe_max"])


def test_supuestos_reflejan_valores_activos() -> None:
    config = cargar_config(None, ["filtro.importe_max=50000", "filtro.tipos_contrato=[servicios]"])
    supuestos = config.supuestos()
    assert list(supuestos) == [f"S{i}" for i in range(1, 12)]
    assert "50.000" in supuestos["S2"]
    assert "servicios" in supuestos["S9"]


def test_api_key_desde_entorno(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-prueba")
    config = cargar_config(None)
    assert config.anthropic_api_key is not None
    assert config.anthropic_api_key.get_secret_value() == "sk-prueba"


def test_env_con_variables_de_la_web(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lineas = ["NEXT_PUBLIC_BASE_PATH=/pliegos-ai", "NEXT_PUBLIC_REPO_URL=https://example.com/repo"]
    (tmp_path / ".env").write_text(chr(10).join(lineas), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert cargar_config(RAIZ / "config.yaml").filtro.importe_max > 0
