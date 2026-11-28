"""Publica los resultados para la web (paso `--paso web`).

Copia `output/resultado_<fecha>.json` → `public/data/<fecha>/resultado.json` (y el Excel si existe) y
regenera `public/data/index.json` con una entrada por fecha publicada, la más reciente primero.
Nunca publica datos de ejemplo (`es_ejemplo=true`).
"""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

from licitaciones.report.resultado import leer_json


class DatosDeEjemplo(ValueError):
    """Se intentó publicar un resultado marcado como ejemplo."""


def publicar(fecha: date, salida: Path, web_datos: Path) -> Path:
    origen = salida / f"resultado_{fecha.isoformat()}.json"
    resultado = leer_json(origen)
    if resultado.es_ejemplo:
        raise DatosDeEjemplo(f"{origen} es un resultado de ejemplo: no se publica en la web")
    destino = web_datos / fecha.isoformat()
    destino.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(origen, destino / "resultado.json")
    excel = salida / f"resultado_{fecha.isoformat()}.xlsx"
    if excel.exists():
        shutil.copyfile(excel, destino / "resultado.xlsx")
    return regenerar_indice(web_datos)


def regenerar_indice(web_datos: Path) -> Path:
    entradas = []
    for archivo in sorted(web_datos.glob("*/resultado.json"), reverse=True):
        r = leer_json(archivo)
        if r.es_ejemplo:
            continue
        entradas.append(
            {
                "fecha": r.fecha.isoformat(),
                "generado": r.generado.isoformat(timespec="seconds"),
                "incluidas": r.resumen.incluidas,
                "descartes": len(r.descartes),
                "con_pliegos_leidos": r.resumen.con_pliegos_leidos,
                "es_ejemplo": False,
            }
        )
    web_datos.mkdir(parents=True, exist_ok=True)
    indice = web_datos / "index.json"
    indice.write_text(json.dumps(entradas, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return indice
