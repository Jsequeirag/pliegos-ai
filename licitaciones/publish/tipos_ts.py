"""Genera `lib/types.ts` y `specs/contracts/resultado.schema.json` desde los modelos pydantic.

`ResultadoDia` incluye `ExtraccionPliegos`, cuyo esquema está alineado con
`specs/contracts/extraccion.schema.json` por test. Así la web y el pipeline comparten tipos.
Uso: `python tasks.py tipos`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from licitaciones.models import ResultadoDia

RAIZ = Path(__file__).resolve().parents[2]
CABECERA = (
    "// Archivo generado por `python tasks.py tipos` desde licitaciones/models.py (ResultadoDia).\n"
    "// No editar a mano: regenerar cuando cambien los modelos o specs/contracts/extraccion.schema.json.\n\n"
)


def esquema() -> dict[str, Any]:
    return ResultadoDia.model_json_schema(mode="serialization")


def _tipo(nodo: dict[str, Any]) -> str:
    if "$ref" in nodo:
        return str(nodo["$ref"].split("/")[-1])
    if "anyOf" in nodo:
        return " | ".join(dict.fromkeys(_tipo(n) for n in nodo["anyOf"]))
    if "enum" in nodo:
        return " | ".join("null" if v is None else json.dumps(v, ensure_ascii=False) for v in nodo["enum"])
    if "const" in nodo:
        return json.dumps(nodo["const"], ensure_ascii=False)
    tipo = nodo.get("type")
    if isinstance(tipo, list):
        return " | ".join(_tipo({**nodo, "type": t}) for t in tipo)
    if tipo == "array":
        interno = _tipo(nodo.get("items", {}))
        return f"({interno})[]" if "|" in interno else f"{interno}[]"
    if tipo == "object":
        if "additionalProperties" in nodo and isinstance(nodo["additionalProperties"], dict):
            return f"Record<string, {_tipo(nodo['additionalProperties'])}>"
        return "Record<string, unknown>"
    return {"string": "string", "integer": "number", "number": "number", "boolean": "boolean", "null": "null"}.get(
        str(tipo), "unknown"
    )


def _interfaz(nombre: str, nodo: dict[str, Any]) -> str:
    requeridos = set(nodo.get("required", []))
    lineas = []
    if nodo.get("description"):
        lineas.append(f"/** {nodo['description'].strip()} */")
    lineas.append(f"export interface {nombre} {{")
    for campo, definicion in nodo.get("properties", {}).items():
        opcional = "" if campo in requeridos else "?"
        lineas.append(f"  {campo}{opcional}: {_tipo(definicion)};")
    lineas.append("}")
    return "\n".join(lineas)


def generar_ts() -> str:
    raiz = esquema()
    bloques = [_interfaz(nombre, nodo) for nombre, nodo in sorted(raiz.get("$defs", {}).items())]
    bloques.append(_interfaz("ResultadoDia", raiz))
    bloques.append(
        "/** Entrada de public/data/index.json (una por fecha publicada). */\n"
        "export interface EntradaIndice {\n  fecha: string;\n  generado: string;\n  incluidas: number;\n"
        "  descartes: number;\n  con_pliegos_leidos: number;\n  es_ejemplo: boolean;\n}"
    )
    return CABECERA + "\n\n".join(bloques) + "\n"


def escribir(raiz: Path = RAIZ) -> list[Path]:
    ts = raiz / "lib" / "types.ts"
    ts.parent.mkdir(parents=True, exist_ok=True)
    ts.write_text(generar_ts(), encoding="utf-8")
    contrato = raiz / "specs" / "contracts" / "resultado.schema.json"
    contrato.write_text(json.dumps(esquema(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return [ts, contrato]
