"""Tareas del proyecto (sustituye a make/just, que no hay en Windows).

Uso:
    python tasks.py test [args de pytest]     # p. ej. tests/test_config.py::test_override_cli_gana_al_yaml
    python tasks.py lint                      # ruff check + ruff format --check + mypy --strict
    python tasks.py format                    # ruff format + ruff check --fix
    python tasks.py run [args de pipeline]    # p. ej. --fecha 2026-11-24 --paso filtrar --sin-ia

Usa el mismo intérprete con el que se lanza, así que ejecútalo con el .venv activado
(o con .venv\\Scripts\\python.exe tasks.py ...).
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
PY = sys.executable
CODIGO_PYTHON = ["licitaciones", "tests", "tasks.py", *(["pipeline.py"] if (RAIZ / "pipeline.py").exists() else [])]


def _ejecutar(*comandos: Sequence[str]) -> int:
    """Ejecuta los comandos en orden; devuelve el primer código de salida distinto de 0 (o 0)."""
    for comando in comandos:
        print(f"$ {' '.join(comando)}", flush=True)
        codigo = subprocess.call(list(comando), cwd=RAIZ)
        if codigo != 0:
            return codigo
    return 0


def test(args: list[str]) -> int:
    return _ejecutar([PY, "-m", "pytest", *args])


def lint(args: list[str]) -> int:
    return _ejecutar(
        [PY, "-m", "ruff", "check", *CODIGO_PYTHON],
        [PY, "-m", "ruff", "format", "--check", *CODIGO_PYTHON],
        [PY, "-m", "mypy", *args],
    )


def format_(args: list[str]) -> int:
    return _ejecutar(
        [PY, "-m", "ruff", "format", *CODIGO_PYTHON],
        [PY, "-m", "ruff", "check", "--fix", *CODIGO_PYTHON],
    )


def run(args: list[str]) -> int:
    if not (RAIZ / "pipeline.py").exists():
        print("pipeline.py todavía no existe (llega en T004).", file=sys.stderr)
        return 1
    return _ejecutar([PY, "pipeline.py", *args])


TAREAS: dict[str, Callable[[list[str]], int]] = {"test": test, "lint": lint, "format": format_, "run": run}


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in TAREAS:
        print(__doc__)
        return 0 if argv and argv[0] in ("-h", "--help") else 2
    return TAREAS[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
