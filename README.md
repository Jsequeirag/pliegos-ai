# pliegos-ai · Licitaciones de desarrollo web, software e inteligencia artificial

**Resultados en la web: https://jsequeirag.github.io/pliegos-ai/**

Pipeline diario que encuentra las licitaciones públicas españolas de **desarrollo web, software e IA por debajo de
70.000 € sin IVA**, lee sus pliegos (PCAP/PPT) y saca los 4 bloques que importan para decidir si presentarse: **qué
piden, cuánto pagan, cómo se puntúa y cuándo cierra**. Cada dato de los pliegos lleva su **cita literal y página**, y
un validador determinista la comprueba: si no la encuentra, el dato queda como «No verificado».

Primer objetivo: el reto de Impulsax para las licitaciones **publicadas el 24/11/2026** (ver `specs/enunciado.md`).

## Resultados del 24/11/2026

| | |
|---|---|
| Candidatas revisadas (alguna publicación ese día) | 3.857 |
| **Licitaciones de web, software e IA < 70.000 € incluidas** | **18** |
| …con los 4 bloques sacados del pliego | 18 (en 2 de ellas algún pliego se descargó a mano de la ficha oficial) |
| Excluidas tras leer el pliego (no son web, software ni IA) | 1 (S-04790-2026, línea de fibra) |
| Citas del pliego sin verificar | **0** |
| Descartes revisables con señal de web, software o IA | 87 |
| Contratos menores de web, software e IA publicados ese día (solo se cuentan, S4) | 79 |

Entregables: [`output/resultado_2026-11-24.xlsx`](output/resultado_2026-11-24.xlsx) (hojas Resumen, Baremos,
Descartes y Supuestos), [`output/informe_2026-11-24.md`](output/informe_2026-11-24.md) y
[`output/resultado_2026-11-24.json`](output/resultado_2026-11-24.json). Cómo se revisó la lista:
[`docs/validacion-2026-11-24.md`](docs/validacion-2026-11-24.md).

### El reto y cómo se cumple

> Saca todas las licitaciones publicadas el 24 de noviembre de 2026 en España relacionadas con desarrollo web,
> software e IA, con un importe inferior a 70.000 €. Para cada una: datos básicos (expediente, órgano, título, enlace
> directo) y 4 bloques de los pliegos: qué piden, cuánto pagan, baremo y cierre.

| Requisito | Cómo se cumple |
|---|---|
| Todas las del 24/11 en España | PLACSP (feed 643) + plataformas autonómicas agregadas (1044); regla S1 de fecha de anuncio; descartes con motivo en la hoja Descartes para poder revisar lo que se queda fuera. |
| Web, software e IA, < 70.000 € | Reglas (CPV + palabras clave en es/ca/eu/gl, importe sin IVA o algún lote < 70.000 €) y clasificación de las dudosas. |
| Datos básicos y enlace directo | Del XML oficial: expediente, órgano, título y enlace a la ficha de PLACSP. |
| Qué piden (3-4 líneas) | Resumen del objeto del PPT/PCAP con cita y página. |
| Cuánto pagan | Sin IVA y con IVA, duración, prórrogas y forma de pago, con cita; se contrasta con el XML. |
| Baremo | Tabla criterio · puntos · cómo se calcula; **fórmula del precio y baja temeraria copiadas literalmente**. Si la fórmula es una imagen o el PDF la parte, se transcribe en «cómo se calcula» con su página. |
| Cierre | Fecha y hora exactas y dónde se presenta; si el pliego remite al anuncio, se usa el del XML marcado «(anuncio)». |

**Cómo se leyeron los pliegos.** No había clave de API para esta ejecución, así que los 4 bloques los sacó
**Claude Code** (el agente con el que se construyó el proyecto) leyendo las páginas extraídas de cada pliego
(`python pipeline.py --fecha 2026-11-24 --paso exportar-agente`). Sus respuestas están en
[`agente/2026-11-24/`](agente/2026-11-24/) y se importan con `--paso importar-agente`, que pasa **el mismo validador
de citas** que la extracción con Sonnet: cada dato tiene que aparecer literalmente en la página citada o queda como
«No verificado». Resultado: 0 citas sin verificar. Con `OPENROUTER_API_KEY` el pipeline hace lo mismo solo.

## Cómo funciona

```
PLACSP 643 + 1044 ─▶ ingest ─▶ normalize ─▶ filtrar ─▶ docs ─▶ extraer ─▶ informe ─▶ web
 (ATOM / ZIP)        caché     CODICE→SQL   reglas+Haiku  PDF+OCR  Sonnet+validador  Excel/MD/JSON  GitHub Pages
```

1. **Ingesta** de los feeds oficiales de datos abiertos (sindicación 643 y plataformas autonómicas agregadas 1044):
   ZIP mensual + feed vivo, caché en disco, 1 petición/s, reintentos y validación (PLACSP devuelve a veces páginas
   truncadas o un HTML de «Request Rejected» con estado 200).
2. **Normalización** del XML CODICE a modelos tipados y SQLite con dedupe por expediente + NIF del órgano.
3. **Filtro**: fecha del anuncio DOC_CN → anuladas → importe sin IVA (o lote de la temática) → temática (CPV 72/48 o palabras
   clave en castellano, catalán, euskera y gallego). Las dudosas las decide **Claude Haiku**; ante la duda, se incluye. Claude se usa a través de
   **OpenRouter** (o la API de Anthropic directamente; `llm.proveedor` en `config.yaml`).
4. **Documentos**: PCAP → PPT → anexos de criterios; texto por página con pdfplumber (tablas en Markdown) y OCR
   Tesseract si una página está vacía.
5. **Extracción** con **Claude Sonnet** y salida estructurada (`specs/contracts/extraccion.schema.json`), validación
   de cada cita en la página ±1 (exacta o rapidfuzz ≥ 90) y contraste de importes y cierre con el XML.
6. **Informe** (Excel, Markdown, JSON) y **web** estática Next.js publicada con GitHub Actions.

Todo es idempotente: repetir una fecha no duplica filas ni vuelve a pagar descargas o llamadas a la IA.

## Ejecutar

Requisitos: Python ≥ 3.11 y Node 22. Opcional: Tesseract con idioma `spa` para pliegos escaneados.

```bash
python -m venv .venv && .venv\Scripts\activate      # Windows (en Linux/macOS: source .venv/bin/activate)
pip install -e ".[dev]"
copy .env.example .env                                # y rellenar OPENROUTER_API_KEY
python pipeline.py --fecha 2026-11-24                 # todos los pasos: ingest → … → web
python pipeline.py --fecha 2026-11-24 --paso filtrar --sin-ia
python pipeline.py --fecha 2026-11-24 --paso informe-runs   # tiempos, tokens y coste
npm install && npm run dev                            # web en http://localhost:3000
```

Pasos: `ingest`, `filtrar`, `docs`, `extraer`, `informe`, `web`, `informe-runs`. Opciones: `--sin-ia`, `--forzar`,
`--modo feed|zip|auto`, `--set clave=valor` (cualquier valor de `config.yaml`). Sin `--fecha` se procesa ayer en hora
de Madrid. Ejecución diaria desatendida: [`docs/ejecucion-diaria.md`](docs/ejecucion-diaria.md).

Desarrollo: `python tasks.py test` (288 tests, sin red: fixtures reales y respuestas de la IA grabadas),
`python tasks.py lint` (ruff + mypy --strict), `npm run build && npm run check` (web + enlaces).

## Supuestos

Todos son configurables en `config.yaml` y se imprimen en cada informe.

| # | Supuesto | Valor por defecto | Configurable |
|---|----------|-------------------|--------------|
| S1 | "Publicada el día X" = fecha de publicación del **anuncio de licitación** (documento `DOC_CN` / `ValidNoticeInfo` con `NoticeTypeCode=DOC_CN`) en zona horaria Europe/Madrid. No cuenta la fecha `updated` del feed ni anuncios previos (DOC_PIN) ni rectificaciones posteriores. **Si no hay DOC_CN** (pasa en agregadas): se usa la primera publicación de `ValidNoticeInfo` que no sea DOC_PIN ni rectificación; si tampoco la hay, el `updated` de la primera versión vista de la entrada. Se marca `fecha_fuente=aproximada` y, si cae el día X, **entra** (principio V) con ese aviso en `motivo_inclusion`. Las del día X que solo son rectificación o anuncio previo van a Descartes con su motivo. | `DOC_CN` + fallback marcado | `filtro.fecha_tipo` |
| S2 | "Importe inferior a 70.000 €" = **presupuesto base de licitación sin IVA** (`TaxExclusiveAmount`) < 70.000. Si falta, se usa el valor estimado (`EstimatedOverallContractAmount`) y se marca `importe_fuente=valor_estimado`. | `presupuesto_sin_iva` | `filtro.campo_importe`, `filtro.importe_max` |
| S3 | Con lotes: entra si el **total** < 70k; si el total ≥ 70k pero algún lote de la temática < 70k, entra marcado `por_lote=true` con los lotes que cumplen. | total o lote | `filtro.permitir_lotes` |
| S4 | "España" = PLACSP (sindicación 643) **+ plataformas autonómicas agregadas** (sindicación 1044). **Contratos menores (1143) excluidos**: el enunciado pide "licitaciones publicadas" con bloques sacados de los pliegos (PCAP/PPT) y plazo de cierre, y un contrato menor no tiene licitación abierta, ni pliegos, ni cierre (se publica ya adjudicado). Para que el evaluador vea la decisión, el informe y el README indican cuántos contratos menores de web, software e IA < 70k se publicaron el día X (conteo con el feed 1143, sin leer pliegos). | 643 + 1044 (+ conteo de 1143) | `fuentes` |
| S5 | "Relacionadas con desarrollo web, software e IA" = CPV 72\* (servicios informáticos) o 48\* (software) **o** palabras clave de web, software o IA en título/objeto/lotes (es, ca, eu, gl). Casos dudosos (palabra clave sin CPV de software o informática, o CPV de software o informática de puro hardware/telecom) los decide Claude Haiku con motivo. | reglas + Haiku | `filtro.cpv_prefijos`, `filtro.keywords` |
| S6 | Se excluyen anuncios anulados/desistidos (`estado` ANUL) a la fecha de ejecución. | sí | `filtro.excluir_anuladas` |
| S7 | Dedupe: misma licitación en dos feeds = mismo (`expediente` normalizado + NIF órgano). Se conserva la versión con más documentos y se anota `fuentes=[...]`. | sí | — |
| S8 | Hora de cierre: la del XML (`TenderSubmissionDeadlinePeriod`). Si el pliego da otra, se muestran ambas y se marca `discrepancia_cierre=true`. | XML + pliego | — |
| S9 | **Tipo de contrato: no se filtra.** El enunciado dice "todas las licitaciones" relacionadas con web, software e IA, sin limitar el tipo. Entran servicios, suministros (licencias y productos de software, CPV 48) y mixtos; la temática (S5) es lo que decide. El tipo (`TypeCode`) se muestra en la ficha. | todos | `filtro.tipos_contrato` (vacío = todos) |
| S10 | **Documentos desde la ficha oficial.** Si el XML no enlaza PCAP/PPT, se leen de la ficha oficial de la licitación: la página de PLACSP o la de la plataforma autonómica a la que apunta el enlace de la entrada ATOM. Es fuente oficial (principio I); lo prohibido son buscadores o agregadores de terceros. Solo se sigue ese enlace, a 1 petición/s y con caché. | sí | `documentos.fallback_ficha` |
| S11 | **Importe con o sin IVA.** El enunciado no lo precisa; se aplica S2 (sin IVA). Por recall, las que superan 70k sin IVA pero cumplen otra lectura razonable (p. ej. valor estimado < 70k) van a Descartes con el motivo `importe` para revisión. | sin IVA + descartes | `filtro.campo_importe` |

## Limitaciones conocidas

- **Lectura de pliegos pendiente de clave**: sin `OPENROUTER_API_KEY` (o `ANTHROPIC_API_KEY` con
  `llm.proveedor: anthropic`) los 4 bloques no se extraen y las dudosas se
  incluyen sin clasificar. Con la clave: `python pipeline.py --fecha 2026-11-24 --paso filtrar` y después
  `--paso extraer`, `--paso informe` y `--paso web`.
- **OCR**: requiere Tesseract instalado; sin él, las páginas escaneadas se registran sin texto.
- **Formatos**: se leen PDF, DOCX y HTML; los `.doc` antiguos quedan registrados como error.
- **Contraste manual** con el buscador de PLACSP pendiente de hacer por una persona (`docs/validacion-2026-11-24.md`).
- Las autonómicas solo entran a través del feed agregado de PLACSP: si una plataforma publica con retraso, la
  licitación aparece en la ejecución del día en que llega al feed.

## Estructura

- `licitaciones/`: pipeline (ingest, normalize, filter, documents, extract, report, publish, llm).
- `app/`, `components/`, `lib/`: web Next.js; datos en `public/data/`.
- `specs/`: constitución, especificación, plan, modelo de datos, contratos y tareas (método SDD).
- `tests/`: tests con fixtures reales de PLACSP y pliegos reales.
- `docs/`: validación del 24/11, ejecución diaria y conversación con la IA.
