# Tareas: 001-licitaciones-diarias

Formato: `T### [P] [HUx] Descripción → Hecho cuando`.
`[P]` = paralelizable (archivos distintos, sin dependencia). Los tests van **antes** de la implementación (principio VI).
Marca `[x]` al terminar y haz commit por tarea o grupo pequeño.

## Fase 0 · Setup
- [x] T001 Crear estructura de carpetas de `plan.md`, `pyproject.toml` (Python ≥ 3.11, deps), `.gitignore` (`data/`, `.env`, `output/*.xlsx` opcional), `.env.example` → `pip install -e .[dev]` funciona.
- [x] T002 [P] `config.yaml` con todos los supuestos de spec §2 + `licitaciones/config.py` (pydantic-settings) → test carga valores por defecto y override por CLI.
- [x] T003 [P] Configurar `ruff`, `mypy`, `pytest` y `tasks.py` (`python tasks.py test`, `python tasks.py lint`, `python tasks.py run --fecha ...`).
- [x] T004 [P] `pipeline.py` esqueleto con argparse (`--fecha`, `--paso`, `--sin-ia`, `--forzar`, `--modo`) que solo imprime el plan → `python pipeline.py --fecha 2026-11-24 --paso ingest` no falla.

## Fase 1 · Fundamentos (bloquea todo lo demás)
- [x] T010 `models.py`: Licitacion, Lote, Decision, Documento, DocPagina, Extraccion, Run (data-model.md) → test de serialización ida/vuelta.
- [x] T011 `db.py`: crear esquema SQLite, `upsert_licitacion`, `get_candidatas(fecha)`, registro de `runs` → test de upsert idempotente y dedupe por (expediente_norm, organo_nif).
- [x] T012 `llm/client.py`: wrapper del SDK `anthropic` con caché por hash en `llm_cache`, contador de tokens/coste, modo `--sin-ia` → test con cliente falso (sin red).

## Fase 2 · HU1 Listado completo del día (P1)
- [x] T020 [P] Descargar y guardar en `tests/fixtures/codice/` 5-10 entradas reales (643 y 1044): con lotes, sin NIF, anulada, con rectificación, autonómica → archivos presentes.
- [x] T021 Tests de `normalize/codice.py` sobre los fixtures (expediente, órgano, importes, CPV de lotes, plazo, publicaciones DOC_CN) → tests en rojo.
- [x] T022 Implementar `normalize/codice.py` (escrito desde cero según CODICE + `ValidNoticeInfo`; no hay prototipo) → T021 en verde.
- [x] T023 Tests de `filter/rules.py`: fecha DOC_CN (incl. caso rectificación del 24 con anuncio del 23), importe sin IVA / valor estimado / lotes, CPV 72/48, hardware, keywords es/ca/eu/gl, negativas → rojo.
- [x] T024 Implementar `filter/rules.py` → T023 en verde; cada decisión con motivos.
- [x] T025 `ingest/placsp.py`: feed ATOM paginado con parada por fecha, modo ZIP mensual, modo `auto`, caché por hash, reintentos y 1 req/s → test con servidor HTTP falso (`responses`); prueba manual real en la máquina local.
- [x] T026 `filter/llm_classifier.py` con Haiku (`claude-haiku-5-5`) y salida estructurada `{relevante, confianza, motivo}`; prompt "ante la duda, true" → test con respuestas grabadas; umbral configurable.
- [x] T027 Orquestar pasos ingest → normalize → filter en `pipeline.py`; guardar descartes con señal TI → ejecución real con `--fecha 2026-11-24 --paso filtrar --sin-ia` lista candidatas en consola.
- [ ] T028 **Checkpoint HU1**: revisar a mano la lista del 24/11 contra una búsqueda en PLACSP (fecha de publicación 24/11/2026, cualquier tipo de contrato (S9), CPV 72/48) y anotar diferencias en `docs/validacion-2026-11-24.md`; ajustar keywords/CPV.

## Fase 3 · HU2 Ficha con los 4 bloques (P1)
- [ ] T030 [P] Fixtures: 3-4 pliegos reales (PCAP con fórmula, PCAP escaneado, PPT, anexo de criterios) en `tests/fixtures/pliegos/`.
- [x] T031 `documents/locate.py`: URLs de PCAP/PPT/anexos desde el XML (+ fallback a HTML de la ficha) → test con fixtures XML.
- [x] T032 `documents/extract_text.py`: pdfplumber por página + tablas en Markdown + OCR por página vacía + DOCX/HTML; caché en `doc_paginas` → test: el escaneado devuelve texto vía OCR; segunda llamada no re-extrae.
- [x] T033 Tests de `extract/validator.py`: cita exacta, cita con saltos de línea, cita en página vecina, cita inventada → "No verificado", contraste importe/fecha XML → rojo.
- [x] T034 Implementar `extract/validator.py` (normalización + rapidfuzz) → T033 en verde.
- [x] T035 `extract/pages.py`: selección de páginas por bloque (regex de plan.md), pliego corto entero → test: en el fixture la página de la fórmula está entre las seleccionadas.
- [x] T036 `extract/llm_extractor.py`: Sonnet (`claude-sonnet-5-5`) con `output_config.format` = `contracts/extraccion.schema.json`, páginas marcadas `[DOC=… pág=N]`, system prompt cacheable, manejo de `refusal`/`max_tokens` → test con respuesta grabada valida contra el schema.
- [ ] T037 Integrar: docs → extraer → validar → guardar `Extraccion`; `es_ti=false` → `excluida_por_pliego` → ejecución real sobre 3 candidatas del 24/11, revisar a mano cada cita.
- [ ] T038 **Checkpoint HU2**: medir SC-03 y SC-04 en las candidatas del 24/11; anotar en `docs/validacion-2026-11-24.md`.

## Fase 4 · HU3 Entregables (P1)
- [ ] T040 [P] `report/excel.py`: hojas Resumen, Baremos, Descartes, Supuestos con columnas de plan.md, filtros y anchos → test abre el xlsx y comprueba hojas/columnas.
- [ ] T041 [P] `report/markdown.py` + `templates/informe.md.j2`: cabecera (supuestos, totales, coste) + sección por licitación con los 4 bloques y tabla de baremo → test de snapshot.
- [ ] T042 `output/resultado_<fecha>.json` → valida contra modelos pydantic.
- [ ] T043 Ejecución completa `python pipeline.py --fecha 2026-11-24` → Excel + MD + JSON en `output/`.

## Fase 4b · HU3b Web pública de resultados (P1)
- [ ] T044 [P] Fixture `tests/fixtures/resultado_ejemplo.json` (2 licitaciones ficticias marcadas como ejemplo, solo para tests) → valida contra los modelos.
- [ ] T045 Crear la app Next.js en la raíz del repo con `create-next-app` (App Router, TypeScript, Tailwind, ESLint, sin `src/`); `next.config.ts` con `output: 'export'`, `basePath` por env, `trailingSlash`, `images.unoptimized` → `npm run build` genera `out/`.
- [ ] T046 [P] `lib/types.ts` generado desde `contracts/extraccion.schema.json` + `lib/data.ts` (lectura de `public/data/` en build) → `tsc --noEmit` en verde con el fixture.
- [ ] T047 Rutas `/`, `/[fecha]`, `/[fecha]/[expediente]`, `/[fecha]/descartes`, `/metodologia` con `generateStaticParams`; botón **Ver en GitHub**; aviso "Resultados pendientes de ejecución" si `index.json` está vacío → build con fixture genera todas las páginas; build sin datos genera portada con aviso.
- [ ] T048 [P] Tabla con TanStack Table (búsqueda y orden), ficha con citas y estados ("No verificado" ámbar, discrepancias rojo), diseño móvil → prueba manual en móvil y escritorio.
- [ ] T049 `licitaciones/publish/web_data.py` + `--paso web` (copia JSON/Excel a `public/data/`, genera `index.json`) → test en Python con el fixture.
- [ ] T049b [P] Comprobación de enlaces sobre `out/` (p. ej. `linkinator` o script propio) en `npm run check` → sin enlaces rotos (SC-06).
- [ ] T049c `.github/workflows/pages.yml` (build Next.js + deploy) y activar Pages (Source: GitHub Actions), publicando ya la web "pendiente" → la URL pública carga y el botón a GitHub funciona. (Opcional: proyecto en Vercel con la raíz por defecto.)

## Fase 5 · HU4 Ejecución diaria (P2)
- [ ] T050 Sin `--fecha` = ayer en Europe/Madrid → test.
- [ ] T051 Idempotencia: segunda ejecución → 0 llamadas LLM nuevas y mismas filas (SC-05) → test de integración con cliente falso.
- [ ] T052 [P] Errores parciales: un PDF corrupto no para el lote; contador en `runs` → test.
- [ ] T053 [P] `docs/ejecucion-diaria.md` con cron, Programador de tareas de Windows y `.github/workflows/diario.yml` (`runs-on: self-hosted`); el job termina con `git commit && git push` de `output/` y `public/data/` para que la web se actualice sola.

## Fase 6 · HU5 Auditoría (P3)
- [ ] T060 Comando `python pipeline.py --fecha X --paso informe-runs` que muestra tiempos, tokens y coste por run.
- [ ] T061 Revisión de la hoja Descartes y ajuste final de filtros; documentar cambios en `docs/validacion-2026-11-24.md`.

## Fase 7 · Entrega del reto
- [ ] T070 README final: qué hace, cómo se ejecuta, supuestos, resultados del 24/11 y limitaciones conocidas.
- [ ] T071 Repo público en GitHub con `output/` y `public/data/` del 24/11 (ver `specs/entregables.md`).
- [ ] T071b Tras la ejecución real en local: revisar la web con `npm run dev`, `git push`, comprobar que la URL de GitHub Pages muestra los datos del 24/11 y que todo enlace (repo, Excel, JSON, fichas oficiales) funciona.
- [ ] T072 Exportar la conversación con Claude Code (`/export`) a `docs/conversacion-ia.md`.
- [ ] T073 Grabar vídeo de 2-4 min siguiendo el guion de `specs/entregables.md`.
- [ ] T074 Rellenar el formulario antes del **viernes 5/12/2026 23:59 (hora peninsular)**.

## Dependencias
Fase 0 → Fase 1 → (Fase 2 ∥ T030-T035 ∥ T044-T048, T049c) → T036-T038 → Fase 4 → T049, T049b → Fases 5-6 → Fase 7.
Consejo: haz T045 + T047 + T049c pronto (web "pendiente" ya publicada) para tener la URL definitiva desde el primer día.
Ruta mínima para entregar: T001-T004, T010-T012, T020-T028, T030-T038, T040-T049c, T070-T074 (incl. T071b).
