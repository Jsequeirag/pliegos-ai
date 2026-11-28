# Constitución del proyecto: Licitaciones TI

Versión 1.0.1 · Ratificada: 2026-11-28

Estos principios mandan sobre cualquier spec, plan o tarea. Si una decisión técnica choca con
un principio, gana el principio y la decisión se documenta en `plan.md` → "Desviaciones".

## I. Fuente oficial primero (NO NEGOCIABLE)
- Los datos de licitación salen de los **datos abiertos oficiales de PLACSP** (sindicación ATOM/CODICE),
  incluido el feed de **plataformas autonómicas agregadas**. Nada de scrapear buscadores de terceros.
- La ficha oficial de cada licitación (PLACSP o la plataforma autonómica enlazada desde la entrada ATOM) es fuente
  oficial: se puede leer para localizar pliegos cuando el XML no los enlaza.
- Si un dato estructurado existe en el XML CODICE, se usa el XML; el LLM solo lee pliegos.
- Toda licitación conserva su `id_entry` ATOM y el enlace directo a su ficha en PLACSP.

## II. Cero invención: cita o "No verificado" (NO NEGOCIABLE)
- Cada campo extraído de un pliego lleva **cita literal + documento + página**.
- Un validador determinista comprueba que la cita aparece (normalizada) en el texto de esa página.
  Si no aparece, el campo pasa a **"No verificado"** y se lista en `no_verificado`.
- Fórmulas de precio y umbrales de baja temeraria se copian **literalmente**; nunca se reescriben ni se "interpretan".

## III. Determinista antes que IA
- Orden fijo: reglas (fecha, CPV, importe) → LLM barato (Haiku) solo para casos dudosos →
  LLM potente (Sonnet) solo para leer pliegos de las candidatas finales.
- Cada decisión de filtrado queda registrada con su motivo (`motivo_inclusion` / `motivo_descarte`).

## IV. Reproducible e idempotente
- Un solo comando: `python pipeline.py --fecha AAAA-MM-DD`. Repetirlo no duplica filas ni vuelve a
  pagar llamadas LLM ni descargas: todo se cachea (feeds, PDFs, texto por página, respuestas LLM por hash).
- Configuración en `config.yaml` + variables de entorno; ningún valor mágico en el código.

## V. Recall antes que precisión (con auditoría)
- El reto se corrige contra la lista real del día: **perder una licitación es peor que incluir una dudosa**.
- Los descartes con alguna señal TI se guardan en `descartes_relevantes` para revisión humana.

## VI. Test-first en lo crítico
- Parser CODICE, filtro de fecha/importe, dedupe y validador de citas se escriben **con tests antes del código**,
  usando fixtures XML/PDF reales guardadas en `tests/fixtures/`.
- Las llamadas a Claude se prueban con respuestas grabadas (sin red en CI).

## VII. Simplicidad y camino a SaaS
- Hoy: Python + SQLite + archivos. Sin servicios que no hagan falta.
- Pero con fronteras limpias (ingesta / normalización / filtro / documentos / extracción / informe) para
  poder pasar a Postgres + cola + FastAPI sin reescribir la lógica de dominio.

## VIII. Transparencia del uso de IA
- Se registran modelo, tokens y coste por licitación. La conversación con el agente se exporta como entregable.

## Gobierno
- Cambiar un principio exige subir versión (semver) y anotar el motivo aquí.
- Toda PR/commit revisa el checklist de cumplimiento de `plan.md` → "Constitution Check".

## Historial
- 1.0.1 (2026-11-28): el principio I aclara que la ficha oficial de la licitación es fuente oficial (para S10).
  Es una aclaración, no cambia el principio.
