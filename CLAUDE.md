# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

## Project status

Daily pipeline that finds Spanish public tenders (licitaciones) for web development, software and AI below an amount, reads their pliegos (PCAP/PPT) and produces Excel + Markdown + JSON, plus a static results website. First goal: the Impulsax challenge for tenders published on **24/11/2026, < 70.000 € sin IVA**, due **Friday 5/12/2026 23:59 (peninsular time)**.

The Python pipeline (`licitaciones/`, `pipeline.py`) and the static web (Next 16.4, React 19.3, Tailwind 4, no `src/`, `@/*` → root) are implemented; `specs/` holds the design (Spanish) and `specs/tasks.md` the progress.

The Next.js app lives at the repo root (standard Next layout), next to the Python pipeline. Don't create a `web/` folder.

`specs/` is flattened compared with the original spec-kit package (`specs/licitaciones-ti-sdd.zip`, kept as the original): `constitution.md`, `spec.md`, `plan.md`, `tasks.md`, `data-model.md`, `contracts/extraccion.schema.json`, and `entregables.md` (deliverables form, video script). Paths in the zip's original files written as `specs/001-licitaciones-diarias/...`, `.specify/memory/constitution.md` or `docs/entregables.md` refer to these files.

Known gaps between the specs and the disk:
- There is no reference prototype (`../licitaciones-ti/pipeline.py` in the original specs does not exist): feed URLs, the CODICE parser and keywords are written from scratch and checked against real PLACSP fixtures.
- Don't re-enable `cacheComponents`/`partialPrefetching` in `next.config.ts`: `dynamicParams` (required by the static export) is unavailable with Cache Components (see plan.md → Desviaciones).
- Visible texts say «web, software e IA», not «TI» (user decision). Internal names (`senal_ti`, `es_ti`) keep «ti».

## Sources of truth (read before touching code)

1. `specs/constitution.md`: principles; they override spec, plan and tasks. Conflicts get recorded in `plan.md` → "Desviaciones".
2. `specs/spec.md`: assumptions S1–S11, user stories, FR-xxx, success criteria SC-01..06, edge cases.
3. `specs/plan.md`: architecture, modules, tech choices, the "Constitution Check". `specs/arquitectura.md`: architecture of the implemented app (diagrams, stages, data, AI layer, web, operation).
4. `specs/data-model.md` and `specs/contracts/extraccion.schema.json`: entities, integrity rules, and the Sonnet structured-output contract.
   `specs/enunciado.md`: the literal challenge statement; what gets graded is the 24/11 list and the 4 blocks.
   `specs/analisis-requisitos.md`: requirements review with open questions and spec gaps; check which are still open before the affected tasks.
5. `specs/tasks.md`: work **one task at a time, in order** unless told otherwise. Before starting, state the task and its "Hecho cuando". When finished: lint + tests, mark `[x]`, propose a commit.

If the spec is ambiguous or impossible, stop and ask. If you decide something, record it in `plan.md` → "Desviaciones" or as a new assumption in `spec.md` §2. Don't add dependencies that aren't in `plan.md` without saying so.

## Non-negotiable domain rules

- Data comes only from the official PLACSP open-data ATOM/CODICE feeds (sindicación 643 + 1044 autonómicas agregadas). No scraping of third-party search engines; the tender's own official page is allowed to find pliegos (S10). Structured data comes from the XML; the LLM is used **only** to classify doubtful cases (Haiku) and to read pliegos (Sonnet).
- "Publicada el día X" = date of the DOC_CN notice in `ValidNoticeInfo`, Europe/Madrid (not feed `updated`, not rectifications: the **first** DOC_CN date counts). Without DOC_CN, S1 defines a fallback marked `fecha_fuente=aproximada`. Amount = presupuesto base **sin IVA** (`TaxExclusiveAmount`), falling back to valor estimado, marked as such. Lots rule: S3.
- Recall over precision: when the thematic filter is unsure, **include** and record the reason (`motivo_inclusion` / `motivo_descarte`). Discards with any IT signal go to `descartes_relevantes`.
- Every field extracted from a pliego carries a literal `cita` + `documento` + `pagina`. A deterministic validator (normalize, substring on page ±1, rapidfuzz ≥ 90) checks it; if it fails, the value becomes **"No verificado"** and is listed in `no_verificado`. Price formulas and baja temeraria thresholds are copied literally, never paraphrased.
- Fixed order: rules (date, CPV, amount) → Haiku for doubtful → Sonnet only for the final candidates.
- Idempotent: rerunning a date duplicates no rows and repays no download or LLM call (cache at every stage, upsert by `expediente_norm` + `organo_nif`).
- Test-first (red, then green) for the CODICE parser, date/amount filters, dedupe and citation validator, using real fixtures in `tests/fixtures/`. LLM calls are tested with recorded responses, never network.

## Architecture

`cli.py` parses the arguments and runs the steps; each step is a function in `orquestador.py` that shares a `Contexto` (config, SQLite connection, `Run`), reads from and writes to `data/licitaciones.db`, and records counters and errors in `runs`. One failed document or API call never stops the batch; the exit code is 1 if there were errors.

Python ≥ 3.11 package (the local venv uses the installed 3.12) `licitaciones/` with clean stage boundaries (to migrate later to Postgres + queue + FastAPI without rewriting domain logic):

`ingest/placsp.py` (paginated ATOM following `rel=next` until before `fecha − 3 días`, or monthly ZIP; `auto` = ZIP + live feed; raw pages cached by sha1 in `data/raw/`; 1 req/s, retries) → `normalize/codice.py` (parse by XML local-name → pydantic `Licitacion` → SQLite upsert/dedupe) → `filter/rules.py` (date → anulada → amount → topic; returns `incluir | descartar | dudoso` + reasons; CPV 72*/48* minus hardware, multilingual keywords es/ca/eu/gl) + `filter/llm_classifier.py` → `documents/` (locate PCAP → PPT → cuadro de características/carátula → criteria annexes; pdfplumber per page, tables as Markdown, OCR with Tesseract `spa` when a page has < 50 chars; cached in `doc_paginas`) → `extract/` (regex page selection per block, Sonnet structured output, validator, XML vs pliego cross-check → `discrepancias`) → `report/` (Excel sheets Resumen, Baremos, Descartes, Supuestos; Markdown via jinja2; `output/resultado_<fecha>.json`) → `publish/web_data.py` (copies JSON/Excel to `public/data/<fecha>/`, rewrites `index.json`).

`licitaciones/models.py` (pydantic) is the single source of types: `ExtraccionPliegos` must match `specs/contracts/extraccion.schema.json` (checked by a test) and `ResultadoDia` is the published result.

Two ways to fill gaps without an API key, both through the same citation validator:
- **Agent route** (`licitaciones/agente.py`, used for 24/11): `--paso exportar-agente` writes page texts to `data/agente/<fecha>/`; the agent writes `agente/<fecha>/<licitacion_id>.json` and `clasificacion.json`; `--paso importar-agente` validates and saves them. File names are SQLite row ids, so they only match the database they were exported from: don't import them into a rebuilt database. Rerunning `filtrar` without an API key resets the doubtful decisions to «incluir», so run `importar-agente` again after it, then `informe` and `web`.
- **Manual pliegos** (`rutas.manual`, `data/manual/<identificador>/PCAP.pdf`, `PPT.pdf`, `ANEXO*.pdf`): take priority over downloads and are never deleted.

Config lives in `config.yaml` + `.env`; no magic values in code. Every assumption S1–S11 is configurable and printed in the report.

### Claude API

- Provider set by `llm.proveedor` in `config.yaml`: `openrouter` (default chosen by the user; `OPENROUTER_API_KEY`, Chat Completions API via `requests`, `response_format` json_schema, models mapped by `llm.modelos_openrouter`) or `anthropic` (official Python `anthropic` SDK, `ANTHROPIC_API_KEY`). Every call goes through `licitaciones/llm/client.py` (cache by hash of model + prompt + pages in `llm_cache`, token/cost counter written to `runs`, `--sin-ia` mode).
- Classifier: `claude-haiku-5-5`, output `{relevante, confianza, motivo}`, prompt says "ante la duda, relevante=true".
- Extractor: `claude-sonnet-5-5` with structured outputs (`output_config.format` = `contracts/extraccion.schema.json`; `tool_choice` can't be forced on this model). Pages sent as text tagged `[DOC=PCAP pág=12]`, stable cacheable system prompt first, variable pages last. Handle `stop_reason` `refusal` and `max_tokens` (≈16000).

### Results website

- Next.js App Router + TypeScript + Tailwind at the repo root, static export (`output: 'export'`) to `out/`, published to GitHub Pages via `.github/workflows/pages.yml` (triggered by pushes to `main` that touch the web's paths, including `public/**`; alternative: Vercel with no root directory). No API routes, middleware/proxy, or anything else that breaks static export.
- It only reads `public/data/` at build time (`lib/data.ts`). Routes: `/`, `/[fecha]`, `/[fecha]/[expediente]`, `/[fecha]/descartes`, `/metodologia`, all via `generateStaticParams` + `dynamicParams = false`. Server Components by default; `"use client"` only for the TanStack Table and other interactive bits.
- `lib/types.ts` and `specs/contracts/resultado.schema.json` are generated from the pydantic models with `python tasks.py tipos`; never edit them by hand.
- Never put example data in `public/data/` as if it were real. With no data, the home page shows "Resultados pendientes de ejecución". Example fixtures live in `tests/fixtures/`. `public/data/` and the day's files in `output/` are committed; `out/`, `.next/`, `data/`, `logs/` are not.

## Commands

Web (from the repo root):
- `npm run dev`: dev server at http://localhost:3000
- `npm run build`: production build (also type-checks)
- `npm run lint`: ESLint (flat config, core-web-vitals + typescript)
- `npm run check`: broken internal links in `out/` (after a build). Unlike `next build` it doesn't read `.env`, so set `NEXT_PUBLIC_BASE_PATH` in the shell to the value used for the build, or every link shows as broken

Python (no make/just on this Windows machine; `tasks.py` replaces them; activate `.venv` first):
```bash
python -m venv .venv && .venv\Scripts\activate
pip install -e ".[dev]"
python tasks.py test   # pytest; single test: python tasks.py test tests/test_x.py::test_y
python tasks.py lint   # ruff check + ruff format --check + mypy --strict (whole package)
python tasks.py format # ruff format + ruff check --fix
python tasks.py tipos  # regenerate lib/types.ts and resultado.schema.json
python tasks.py web-ejemplo # web build with the example fixture, in a temp folder
python pipeline.py --fecha 2026-11-24                     # full run
python pipeline.py --fecha 2026-11-24 --paso filtrar --sin-ia
python pipeline.py --paso web                            # copy results into public/data/
```
CLI flags: `--fecha`, `--paso ingest|filtrar|docs|extraer|informe|web` (full run) or `informe-runs|exportar-agente|importar-agente` (only on request), `--sin-ia`, `--forzar`, `--modo feed|zip|auto`, `--set clave.sub=valor`, `--config`, `--solo-plan` (print the plan and run nothing), `-v`. To try things without touching real data, override `rutas.datos`, `rutas.base_datos`, `rutas.salida` and `rutas.web_datos` with `--set`. No `--fecha` means yesterday in Europe/Madrid.

## Environment

- PLACSP blocks cloud IPs: real downloads only work on the user's local Windows machine. In the cloud, use fixtures.
- OCR needs Tesseract with the `spa` language pack and Poppler installed.
- This folder is its own git repo (`main` → https://github.com/Jsequeirag/pliegos-ai, public; push works through Git Credential Manager, no `gh` CLI). It sits inside the parent repo `F:/Cursos/RAG`, so never `git add` it from the parent.

## Style

- Domain names, log messages and UI text in Spanish.
- Python: typed, small pure functions in `filter/`, `normalize/`, `extract/validator.py`; `logging`, no `print` outside the CLI.
