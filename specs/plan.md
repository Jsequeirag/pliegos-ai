# Plan de implementación: 001-licitaciones-diarias

- **Spec**: [spec.md](./spec.md) · **Modelo de datos**: [data-model.md](./data-model.md) · **Contrato IA**: [contracts/extraccion.schema.json](./contracts/extraccion.schema.json)

## Resumen
Pipeline Python por etapas con caché en disco y SQLite. Reglas deterministas para el grueso del trabajo,
Claude Haiku para clasificar dudosos y Claude Sonnet con salida estructurada y citas para leer pliegos.
Un comando, idempotente, ejecutable a diario en la máquina local.

## Contexto técnico
| Aspecto | Elección | Motivo |
|---|---|---|
| Lenguaje | Python ≥ 3.11 (local: 3.12) | Ecosistema de scraping/PDF/datos |
| HTTP | `requests` + `tenacity` (reintentos) | Simple; PLACSP no necesita async |
| XML | `lxml` (iterparse, búsqueda por local-name) | Rápido y robusto a namespaces CODICE |
| Modelo | `pydantic` v2 | Validación + JSON Schema gratis |
| Persistencia | SQLite (`sqlite3` estándar) | Cero infraestructura; migrable a Postgres |
| PDF | `pdfplumber` (texto y tablas) + `pytesseract`/`pdf2image` como fallback OCR por página | Calidad + coste |
| DOCX/HTML | `python-docx`, `lxml.html` | Pliegos no siempre son PDF |
| IA | SDK oficial `anthropic` (Python) | Ver sección IA |
| Salida | `pandas` + `openpyxl`; Markdown con plantilla `jinja2` | Excel con varias hojas |
| Web | **Next.js** (App Router, TypeScript) con `output: 'export'`, Tailwind CSS (+ shadcn/ui opcional), tabla con búsqueda/orden (TanStack Table) | Elección de José; exportación estática = sin servidor; base reutilizable para el SaaS |
| Hosting | **GitHub Pages** del mismo repo vía GitHub Actions (alternativa: Vercel) | Un solo enlace con resultados y repo |
| CLI | `argparse` (o `typer`) | Un único punto de entrada |
| Config | `config.yaml` + `.env` (`python-dotenv`) | Supuestos configurables (spec §2) |
| Tests | `pytest`, fixtures reales, respuestas LLM grabadas | Principio VI |
| Calidad | `ruff` (check + format) + `mypy --strict` en todo `licitaciones/` | Ver Desviaciones |

## Constitution Check
- [ ] I. Solo datos abiertos PLACSP (643 + 1044); XML manda sobre LLM en datos estructurados.
- [ ] II. Todo campo de pliego con cita+página; validador activo; fórmulas literales.
- [ ] III. Reglas → Haiku (dudosos) → Sonnet (pliegos). Motivo registrado.
- [ ] IV. Un comando, caché en todas las etapas, upsert.
- [ ] V. Ante la duda se incluye; descartes auditables.
- [ ] VI. Tests antes de parser, filtros, dedupe y validador.
- [ ] VII. Módulos con fronteras claras.
- [ ] VIII. Tokens y coste en `runs`.
- [ ] La web solo muestra datos generados por el pipeline; sin datos de ejemplo presentados como reales.

## Arquitectura

```
                ┌──────────────┐
 PLACSP 643 ───▶│ 1. ingest    │  ATOM paginado / ZIP mensual → data/raw (caché por hash)
 PLACSP 1044 ──▶│              │
                └──────┬───────┘
                       ▼
                ┌──────────────┐
                │ 2. normalize │  CODICE → Licitacion (pydantic) → SQLite upsert + dedupe
                └──────┬───────┘
                       ▼
                ┌──────────────┐  fecha DOC_CN · importe < 70k · CPV 72/48 · keywords
                │ 3. filter    │  → incluir / descartar / dudoso ──▶ Claude Haiku (dudosos)
                └──────┬───────┘
                       ▼
                ┌──────────────┐  PCAP/PPT/anexos → data/docs ; pdfplumber por página
                │ 4. documents │  OCR si página vacía ; caché doc_paginas
                └──────┬───────┘
                       ▼
                ┌──────────────┐  páginas candidatas por bloque → Claude Sonnet
                │ 5. extract   │  (structured output, cita+página) → validador de citas
                └──────┬───────┘  → contraste con XML → "No verificado"
                       ▼
                ┌──────────────┐
                │ 6. report    │  Excel (Resumen, Baremos, Descartes, Supuestos) + Markdown + JSON
                └──────┬───────┘
                       ▼
                ┌──────────────┐  JSON + Excel → public/data/ (Python)    
                │ 7. web       │  git push → Actions: next build (export) → GitHub Pages
                └──────────────┘
```

### Estructura del repositorio
```
pliegos-ai/
├── CLAUDE.md
├── README.md
├── config.yaml
├── .env.example
├── pyproject.toml
├── pipeline.py                  # CLI: orquesta etapas
├── licitaciones/
│   ├── config.py                # carga config + supuestos
│   ├── models.py                # pydantic: Licitacion, Lote, Criterio, Documento, Extraccion
│   ├── db.py                    # esquema SQLite, upsert, consultas
│   ├── ingest/placsp.py         # feeds ATOM + ZIP, paginación, caché
│   ├── normalize/codice.py      # parser CODICE → modelos
│   ├── filter/rules.py          # fecha, importe, CPV, keywords
│   ├── filter/llm_classifier.py # Haiku para dudosos
│   ├── documents/locate.py      # URLs de PCAP/PPT/anexos
│   ├── documents/extract_text.py# pdfplumber + OCR por página, DOCX, HTML
│   ├── extract/pages.py         # selección de páginas por bloque
│   ├── extract/llm_extractor.py # Sonnet + JSON schema
│   ├── extract/validator.py     # verificación de citas, contraste XML
│   ├── report/excel.py
│   ├── report/markdown.py
│   ├── publish/web_data.py      # copia JSON/Excel a public/data/ y genera index.json
│   └── llm/client.py            # cliente anthropic, caché por hash, contador de coste
├── templates/informe.md.j2
│                                # ── app Next.js en la raíz (estructura estándar, ver detalle abajo) ──
├── package.json
├── next.config.ts               # output: 'export', basePath, images.unoptimized
├── app/...                      # rutas
├── lib/data.ts                  # lectura y tipos de los JSON (fs en build)
├── lib/types.ts                 # tipos TS alineados con models.py / extraccion.schema.json
├── public/data/                 # index.json + <fecha>/resultado.json + Excel (SÍ se commitea)
├── .github/workflows/pages.yml  # build Next.js + despliegue en GitHub Pages
├── tests/
│   ├── fixtures/                # XML CODICE reales, PDFs de pliegos, respuestas LLM grabadas
│   └── test_*.py
├── data/                        # (gitignored) raw, docs, cache, licitaciones.db
└── output/                      # Excel, Markdown, JSON por fecha
```

## Detalle por etapa

### 1. Ingesta (`ingest/placsp.py`)
- URLs (verificadas el 2026-11-28 en T020; los `rel=next` apuntan a `contrataciondelestado.es`):
  - 643: `https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom`
  - 1044: `https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores.atom`
  - ZIP mensual: mismo path con sufijo `_{AAAAMM}.zip`.
- El feed va del más reciente al más antiguo. Seguir `link[rel=next]` hasta que el `updated` mínimo de la página sea
  < `fecha − margen_dias` (def. 3). Para una fecha pasada (24/11 ejecutado días después) es más fiable el ZIP del mes
  más el feed vivo para lo actualizado después: modo `auto` = ZIP del mes + feed hasta la fecha.
- Guardar cada página como `data/raw/<fuente>/<sha1>.atom`; índice `raw_pages` en SQLite.

### 2. Normalización (`normalize/codice.py`)
- Reutilizar la lógica `parse_entry` del prototipo (ya extrae expediente, órgano, NIF, importes, CPV, lotes, plazo,
  criterios XML, documentos). Añadir: `ValidNoticeInfo` → lista de publicaciones `{tipo, fecha, medio}`.
- `expediente_norm` = mayúsculas, sin espacios ni separadores dobles.
- Upsert por (`expediente_norm`, `organo_nif`); si ya existe con `updated` menor, sustituir y añadir fuente.

### 3. Filtro (`filter/`)
- `rules.py` devuelve `Decision(estado, motivos[])`. Orden: fecha → anulada → importe → temática.
- Temática:
  - `incluir` si algún CPV empieza por 72 o 48 y no es puramente hardware (lista `cpv_hardware`).
  - `dudoso` si hay keyword TI sin CPV TI, o CPV TI-hardware, o CPV 7342/79342200/79822500 con keyword.
  - `descartar` si nada; si hay keyword negativa sin CPV TI → descartar con motivo.
- `llm_classifier.py`: Haiku, una llamada por dudoso (o en lote de 20 por llamada), salida estructurada
  `{relevante, confianza, motivo}`. Instrucción explícita: "Ante la duda, relevante=true".

### 4. Documentos (`documents/`)
- Prioridad: PCAP → PPT → cuadro de características/carátula → anexos con "criterio", "baremo", "valoración" en el nombre.
- Descarga con caché `data/docs/<expediente_norm>/<sha1>.<ext>`; tabla `documentos`.
- `extract_text.py`: por página `pdfplumber.extract_text()`; tablas con `extract_tables()` serializadas en Markdown
  (los baremos suelen ser tablas). Si `len(texto.strip()) < 50` → OCR de esa página (`pdf2image` a 300 dpi +
  `pytesseract lang=spa`). Guardar en `doc_paginas(documento_id, pagina, texto, metodo)`.

### 5. Extracción IA (`extract/`)
- `pages.py`: puntuar páginas por bloque con regex (p. ej. `presupuesto base|IVA|valor estimado`,
  `criterios de adjudicaci|puntuaci|ponderaci`, `anormal|temerari|desproporcionad|art(í|i)culo 149`,
  `plazo de presentaci|fecha l(í|i)mite`, `forma de pago|abono|factura`). Tomar top‑N por bloque + vecinas; límite
  de ~60 páginas por licitación. Si el pliego es corto (< 80 páginas), mandarlo entero.
- `llm_extractor.py`:
  - Modelo `claude-sonnet-5-5`, `output_config.format` con el JSON Schema de `contracts/extraccion.schema.json`
    (structured outputs; en Sonnet 5.5 no se puede forzar `tool_choice`, por eso salida estructurada en vez de herramienta forzada).
  - Páginas enviadas como texto con marcadores `[DOC=PCAP pág=12]`. Sistema estable y cacheable (prompt caching);
    lo variable (páginas) al final.
  - Effort `medium` (ajustar con los fixtures). Manejar `stop_reason == "refusal"` y `max_tokens`.
  - Dato XML se pasa como contexto, pero la regla es "el pliego manda para los 4 bloques; si no está, null".
- `validator.py`:
  - `verificar(cita, doc, pagina)`: normaliza y busca substring en página, pág−1 y pág+1; fuzzy (`rapidfuzz` ≥ 90) para cortes de línea/OCR.
  - Fallo → `valor = "No verificado"`, añade a `no_verificado`.
  - Contraste: |importe_pliego − importe_xml| > 1 € → `discrepancias`; idem fecha de cierre.
- Caché `llm_cache(hash, modelo, respuesta_json, tokens_in, tokens_out, coste)`.

### 6. Informe (`report/`)
- Resumen (columnas): fecha_publicacion, expediente, organo, titulo, enlace, importe_sin_iva, importe_con_iva,
  valor_estimado, duracion, prorrogas, forma_pago, que_piden, formula_precio, baja_temeraria, cierre_fecha_hora,
  donde_presentar, cpv, fuente, motivo_inclusion, no_verificado, discrepancias.
- Baremos: expediente, lote, criterio, tipo (automático/juicio de valor), puntos, como_se_calcula, cita, página.
- Descartes: expediente, titulo, importe, cpv, motivo_descarte.
- Supuestos: tabla de spec §2 con los valores usados en esta ejecución.
- Markdown con `jinja2`; cabecera con contadores y coste IA.

### 7. Web de resultados (Next.js en la raíz del repo)
**Datos (Python, `licitaciones/publish/web_data.py`, paso `--paso web`)**: copia `output/resultado_<fecha>.json` →
`public/data/<fecha>/resultado.json`, el Excel → `public/data/<fecha>/licitaciones.xlsx`, y reescribe
`public/data/index.json` = `[{fecha, n_licitaciones, importe_total, coste_ia, generado}]`. Si no hay resultados,
`index.json` = `[]`.

**App (Next.js 15+, App Router, TypeScript, Tailwind)**:
- `next.config.ts`: `output: 'export'`, `basePath: process.env.NEXT_PUBLIC_BASE_PATH ?? ''` (en Pages = `/pliegos-ai`),
  `trailingSlash: true`, `images: { unoptimized: true }`.
- `lib/data.ts`: funciones server-side que leen `public/data/` con `fs` en build (`getFechas()`, `getResultado(fecha)`,
  `getLicitacion(fecha, slug)`). Tipos en `lib/types.ts` derivados de `contracts/extraccion.schema.json`
  (`json-schema-to-typescript`) para que Python y web no diverjan.
- Rutas (todas Server Components estáticos; `generateStaticParams` + `dynamicParams = false`):
  - `app/page.tsx`: cabecera con botón **Ver en GitHub** (`NEXT_PUBLIC_REPO_URL`); tarjetas (nº licitaciones,
    importe total sin IVA, coste IA, fecha de generación); lista de fechas; resumen de supuestos.
    Si `index.json` está vacío: aviso **"Resultados pendientes de ejecución"** + enlace a metodología (nunca datos de ejemplo como reales).
  - `app/[fecha]/page.tsx`: tabla (Client Component con TanStack Table) con búsqueda y orden por expediente, órgano,
    título, importe, cierre y nº de "No verificado"; botones de descarga Excel/JSON.
  - `app/[fecha]/[expediente]/page.tsx`: ficha con los 4 bloques; cada dato con su cita ("PCAP pág. 12: «…»") en
    tooltip o nota; "No verificado" en ámbar; discrepancias XML/pliego en rojo; enlaces a la ficha oficial.
  - `app/[fecha]/descartes/page.tsx`, `app/metodologia/page.tsx` (diagrama de etapas, enlaces a `specs/`, `CLAUDE.md`
    y `docs/conversacion-ia.md` en GitHub).
- `expediente` → slug seguro para URL (`slugify` del expediente normalizado), guardado en el JSON por el pipeline.
- Metadatos con `generateMetadata` (título, Open Graph); accesible (HTML semántico, contraste AA).
- Calidad: `eslint`, `tsc --noEmit`, test de build (`npm run build` con fixture) y comprobación de enlaces sobre `out/`.

### Publicación en GitHub Pages (alternativa: Vercel)
- Repo público `pliegos-ai`; en *Settings → Pages* elegir **Source: GitHub Actions**.
- `.github/workflows/pages.yml`: `on: push` a `main` con `paths` de la web (`app/**`, `lib/**`, `public/**`, `package*.json`, `next.config.ts`) + `workflow_dispatch`. Job build:
  `actions/checkout` → `actions/setup-node` (Node 20, cache npm, `cache-dependency-path: package-lock.json`) →
  `actions/configure-pages` → `npm ci && npm run build` en la raíz con `NEXT_PUBLIC_BASE_PATH=/pliegos-ai` y
  `NEXT_PUBLIC_REPO_URL` → `actions/upload-pages-artifact` (`path: out`). Job deploy: `actions/deploy-pages`.
  Permisos `pages: write`, `id-token: write`.
- URL resultante: `https://<usuario>.github.io/pliegos-ai/` (es la que se pega en el formulario).
- **Vercel** (opcional): importar el repo (raíz por defecto), sin `basePath`; URL `https://pliegos-ai.vercel.app`.
- Flujo tras la ejecución real en la máquina de José:
  `python pipeline.py --fecha 2026-11-24` (incluye `--paso web`) → `npm run dev` para revisar →
  `git add output public/data && git commit -m "Resultados 2026-11-24" && git push` → en 2-3 min la web pública está actualizada.
- La ejecución diaria (cron) puede terminar con el mismo `git commit && git push` para que la web se actualice sola.

## IA: modelos y uso
| Uso | Modelo | Por qué |
|---|---|---|
| Clasificar dudosos | `claude-haiku-5-5` | Barato y rápido; salida corta |
| Leer pliegos (4 bloques) | `claude-sonnet-5-5` | Buena lectura de documentos largos a coste moderado |
| (opcional) Revisión de casos con muchos "No verificado" | `claude-opus-5-5` | Solo bajo demanda (`--revisar`) |

Notas técnicas: usar el SDK `anthropic` (nunca HTTP a mano), `ANTHROPIC_API_KEY` desde `.env`, reintentos del SDK,
`max_tokens` holgado (≈16000) para extracción, registrar `usage` de cada respuesta en `runs`.

## Ejecución diaria
- Local (recomendado, PLACSP bloquea IPs cloud): `cron` `0 7 * * * cd ~/pliegos-ai && .venv/bin/python pipeline.py >> logs/cron.log 2>&1`
  o Programador de tareas en Windows.
- GitHub Actions con **self-hosted runner** en la máquina local (`runs-on: self-hosted`), `schedule: cron: "0 6 * * *"` (UTC),
  sube `output/` como artefacto y opcionalmente lo commitea en una rama `resultados`.

## Evolución a SaaS (no implementar en v1)
1. SQLite → **Postgres** (mismo esquema; `db.py` detrás de un repositorio).
2. Etapas → **workers** con cola (RQ/Celery + Redis): ingest → filtrar → docs → extraer, reintentos por tarea.
3. **FastAPI**: `/licitaciones?fecha=`, `/licitaciones/{id}`, `/runs`, webhooks.
4. **Dashboard** (la misma app Next.js pasa de export estático a servidor, con login y datos desde FastAPI): filtros, estado "me presento / descartada", comentarios.
5. Perfil de empresa (CPV, keywords, importes, solvencia) para puntuar encaje; alertas email/Slack.
6. Más fuentes directas: perfiles autonómicos no agregados, BOE/DOUE (TED) para > umbral UE.

## Riesgos y mitigación
| Riesgo | Mitigación |
|---|---|
| PLACSP bloquea IPs cloud / ritmo | Ejecutar en local; 1 req/s; caché |
| Fecha DOC_CN ausente en agregadas | Fallback definido en S1 (`fecha_fuente=aproximada`) |
| Pliegos escaneados | OCR por página |
| Alucinaciones del LLM | Citas verificadas + "No verificado" + contraste XML |
| Lista oficial del día distinta por interpretación | Supuestos explícitos e impresos; hoja Descartes |

## Desviaciones
- **2026-11-28 · La app Next.js vive en la raíz del repo, no en `web/`** (decisión de José: estructura estándar de
  Next). Las specs ya están actualizadas con las rutas de la raíz. El pipeline Python convive en la misma raíz
  (`pipeline.py`, `licitaciones/`, `tests/`, `pyproject.toml`), por eso ESLint debe ignorar `.venv/`, `data/` y `output/`.
- **2026-11-28 · Python ≥ 3.11, en local 3.12** (decisión de José). `pyproject.toml` declara `requires-python = ">=3.11"`;
  el `.venv` se crea con el Python 3.12 instalado. CI y código no usan nada exclusivo de 3.12.
- **2026-11-28 · `tasks.py` en vez de `Makefile`/`justfile`** (decisión de José): en Windows no hay `make` ni `just`.
  `python tasks.py test|lint|run --fecha ...` funciona igual en Windows y en GitHub Actions.
- **2026-11-28 · Repo público `pliegos-ai`** (decisión de José): `NEXT_PUBLIC_BASE_PATH=/pliegos-ai`,
  URL `https://<usuario>.github.io/pliegos-ai/`.
- **2026-11-28 · No hay prototipo** `licitaciones-ti/pipeline.py`: URLs de feeds, parser CODICE y keywords se escriben
  desde cero, verificados con fixtures reales descargados de PLACSP (T020).
- **2026-11-28 · `mypy --strict` en todo el paquete** `licitaciones/` (y `tasks.py`), no solo en los módulos núcleo:
  con el proyecto recién empezado es más simple ser estricto desde el principio. Librerías sin tipos
  (`pdfplumber`, `pytesseract`, `pdf2image`, `docx`, `rapidfuzz`) con `ignore_missing_imports`.
- **2026-11-28 · Dedupe y versión que se conserva (T011).** SQLite trata dos `NULL` como distintos, así que la clave
  única es (`expediente_norm`, `clave_organo`), con `clave_organo` = NIF normalizado o, si falta, nombre del órgano
  normalizado (mayúsculas, sin tildes, espacios colapsados). Se conserva la versión con `updated` más reciente y las
  `fuentes` se unen siempre. El desempate "la de más documentos" de S7 se añadirá cuando existan documentos (T030+).
- **2026-11-28 · Candidatas del día (T011).** `get_candidatas(fecha)` devuelve las licitaciones con anuncio de
  licitación ese día, cualquier publicación ese día (p. ej. rectificaciones) o `updated` ese día en Europe/Madrid.
  El filtro (T024) decide; así las rectificaciones del día llegan a Descartes con motivo en vez de perderse.
- **2026-11-28 · Cliente LLM (T012).** Todas las llamadas van por `client.beta.messages.create` con
  `output_config = {effort, format: json_schema}` y el system marcado como cacheable. Añadido respecto al plan:
  **fallback ante rechazo** (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`) para Sonnet/Opus,
  desactivable con `llm.fallback_rechazo`; Haiku no lo admite. Precios (USD/MTok) y tipo de cambio USD→EUR en
  `config.yaml`; el coste se calcula con el modelo que respondió (puede ser el de fallback). `--sin-ia` sirve la caché
  y devuelve `None` si falta. Rechazos, cortes por `max_tokens` y JSON inválido no se cachean, pero se cuentan.
- **2026-11-28 · S1 con datos reales (T021).** No existe código de rectificación en CODICE: `fecha_anuncio_licitacion`
  = la **primera** fecha DOC_CN (cualquier medio y cualquier `IssueDate`); las DOC_CN posteriores son rectificaciones.
  Si no hay DOC_CN, sirve la primera publicación que no sea anuncio previo (`DOC_PIN*`) ni posterior a la licitación
  (`DOC_CAN_ADJ`, `DOC_FORM`, `DOC_MOD`, `ANUL_CN`, `DESISTIMIENTO`); en la práctica `DOC_CD` → `fecha_fuente=aproximada`.
  Si hay publicaciones pero ninguna sirve (p. ej. solo DOC_PIN) → sin fecha (el filtro la manda a Descartes). Solo si
  no hay ninguna publicación se usa `updated` en Europe/Madrid (`aproximada`). `organo_nif` solo de `schemeName="NIF"`.
  `duracion_xml` = "N UNIDAD" (DAY/MON/ANN) o "inicio/fin" si solo hay fechas; prórroga de
  `ContractExtension/OptionValidityPeriod/Description`.
- **2026-11-28 · Web: sin Cache Components (T045).** `dynamicParams` (obligatorio con `output: 'export'` y rutas
  dinámicas) no está disponible con `cacheComponents`, que además exige runtime Node. Se quitan `cacheComponents` y
  `partialPrefetching` de `next.config.ts`. Sin datos, las rutas dinámicas generan un único parámetro `pendiente` que
  muestra "Resultados pendientes de ejecución". Los tipos TS se generan desde los modelos pydantic
  (`python tasks.py tipos`, que también escribe `specs/contracts/resultado.schema.json`), sin dependencias npm extra.
  `python tasks.py web-ejemplo` compila con el fixture de ejemplo en una carpeta temporal (`PLIEGOS_DATOS_DIR`).
- **2026-11-28 · Claude a través de OpenRouter (decisión de José).** `llm.proveedor: openrouter` en `config.yaml`
  (`OPENROUTER_API_KEY` en `.env`); se mantiene `anthropic` como alternativa con el SDK oficial. Mismos modelos
  (Haiku 5.5 y Sonnet 5.5, traducidos a `anthropic/claude-haiku-5.5` y `anthropic/claude-sonnet-5.5`), mismo
  contrato como `response_format` json_schema con `provider.require_parameters: true`, caché de prompts con
  `cache_control` en el system y coste real desde `usage.cost`. Sin dependencias nuevas (`requests`). Diferencias:
  no hay `effort` ni el fallback ante rechazo de Anthropic; un `content_filter`/`refusal` se trata como rechazo.
- **2026-11-29 · Extracción del 24/11 hecha por Claude Code (decisión de José).** Sin clave de API, el agente lee las
  páginas que exporta `--paso exportar-agente` (contexto XML + páginas seleccionadas, máx. 12) y escribe
  `agente/<fecha>/<licitacion_id>.json` (contrato `ExtraccionPliegos`) y `clasificacion.json` (dudosas).
  `--paso importar-agente` aplica el mismo validador de citas y contraste con el XML que la ruta Sonnet y guarda la
  extracción con `modelo = "claude-code (agente)"`. Principio II intacto: ningún dato entra sin cita verificada.
  Además, si el pliego no da el cierre o dónde presentar, se usa el dato del XML marcado «(anuncio)».

- **2026-12-01 · Pliegos descargados a mano (`rutas.manual`, por defecto `data/manual/`).** Algunas plataformas
  autonómicas que llegan por la 1044 (p. ej. Contratos Públicos de Galicia) no enlazan los pliegos en el XML y los
  sirven en una pestaña de la ficha que no se puede leer de forma automática, así que S10 no los encuentra. Ahora se
  pueden descargar a mano **de la ficha oficial** y dejarlos en `data/manual/<identificador>/` (`PCAP.pdf`, `PPT.pdf`,
  `ANEXO*.pdf`; el resto, como `OTRO`). `<identificador>` es cualquier fragmento de ≥ 5 caracteres del expediente o
  del enlace oficial (p. ej. `829652`). Si existe esa carpeta, sus documentos tienen prioridad, se leen en su sitio
  (sin copiarlos ni usar la red) y nunca se borran aunque fallen. Pasan por la misma extracción y el mismo validador
  de citas, así que el principio II no cambia. Como `data/` no se versiona, los PDF se quedan en local; la ficha de
  la web enlaza a la ficha oficial, de donde se descargaron.

- **2026-12-03 · Revisión final del 24/11** (detalle en `docs/validacion-2026-11-24.md`):
  - *Palabras clave*: se añaden «web» y «entorno digital» (y sus formas ca/eu/gl) por un caso real que faltaba (2026-02).
  - *Anexos*: el cuadro de características, la carátula y los «anexos al PCAP» se buscan antes que los de criterios
    (§4 decía solo criterios): ahí suelen estar importe, plazo y baremo.
  - *Importes del Excel y del Markdown*: se muestra el valor del pliego (con cita) y, si falta, el del anuncio. El
    principio I prefiere el XML; aquí el XML sigue en el JSON y toda diferencia sale en `discrepancias`.
  - *Cierre*: si el pliego da un plazo relativo, delante va la fecha del XML marcada «(anuncio)». El contraste no tiene
    en cuenta los segundos.
  - *Fórmulas en imagen o partidas en el PDF*: `formula_precio` queda vacío o literal (aunque salga partido) y la
    transcripción va en `como_se_calcula`, señalada con su página. No pasa por el validador de citas.
  - *Clasificación*: 962/2026 pasa a incluida por el principio V.
  - *Contador*: `con_pliegos_leidos` no cuenta las excluidas tras leer el pliego.

- **2026-12-03 · Los textos visibles ya no dicen «TI»** (decisión del usuario): usan los términos del enunciado,
  «web, software e IA». Cambian web, Excel, informe y motivos; las reglas del filtro y los nombres internos
  (`senal_ti`, `es_ti`) no cambian.

- **2026-12-03 · La web ya no enlaza a GitHub** (decisión del usuario): se quitan el botón de la cabecera y la portada, el
  enlace de Metodología y `NEXT_PUBLIC_REPO_URL`. Cambia lo previsto en `spec.md` (botón al repo) y T047/T049c.
