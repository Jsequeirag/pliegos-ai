"""Auditoría de ejecuciones (HU5): tiempos, tokens y coste por run."""

from __future__ import annotations

import json
import sqlite3
from datetime import date, datetime


def formatear_runs(con: sqlite3.Connection, fecha: date, excluir: int | None = None) -> str:
    filas = con.execute(
        "SELECT * FROM runs WHERE fecha_objetivo = ? AND id != ? ORDER BY id", (fecha.isoformat(), excluir or -1)
    ).fetchall()
    if not filas:
        return f"Sin ejecuciones registradas para el {fecha.strftime('%d/%m/%Y')}."
    lineas = [
        f"Ejecuciones del {fecha.strftime('%d/%m/%Y')}:",
        f"{'run':>4}  {'inicio':16}  {'duración':>9}  {'pasos':28}  {'tokens H/S':>13}  {'coste €':>8}  errores",
    ]
    total = 0.0
    for f in filas:
        inicio = datetime.fromisoformat(f["inicio"])
        duracion = (datetime.fromisoformat(f["fin"]) - inicio).total_seconds() if f["fin"] else None
        pasos = ",".join(json.loads(f["contadores"]))
        errores = len(json.loads(f["errores"]))
        total += f["coste_eur"]
        lineas.append(
            f"{f['id']:>4}  {inicio.strftime('%d/%m/%Y %H:%M'):16}  "
            f"{(f'{duracion:.0f} s' if duracion is not None else 'sin fin'):>9}  {pasos[:28]:28}  "
            f"{f['tokens_haiku']:>6}/{f['tokens_sonnet']:<6}  {f['coste_eur']:>8.4f}  {errores}"
        )
    lineas.append(f"Coste total de la fecha: {total:.4f} €")
    return "\n".join(lineas)
