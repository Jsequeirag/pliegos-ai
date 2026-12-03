# Arquitectura de pliegos-ai

Documento de arquitectura de la aplicación tal como está implementada (28/11/2026). Complementa a
[plan.md](./plan.md) (decisiones y desviaciones), [data-model.md](./data-model.md) (entidades) y
[contracts/](./contracts/) (contratos JSON). Los principios que la gobiernan están en [constitution.md](./constitution.md).

## 1. Visión general

pliegos-ai es un **pipeline por lotes** que se ejecuta una vez al día en una máquina local y una **web estática** que
publica el resultado. No hay servidor de aplicación: la base de datos es un archivo SQLite local y la web se genera en
tiempo de compilación a partir de JSON.

```mermaid
flowchart LR
    subgraph Externo
        PLACSP[(PLACSP<br/>feeds ATOM/CODICE<br/>643 · 1044 · 1143)]
        PLAT[(Plataformas<br/>autonómicas<br/>pliegos PDF)]
        LLM[Claude Haiku / Sonnet<br/>vía OpenRouter<br/>o API de Anthropic]
    end
    subgraph Máquina local
        CLI[pipeline.py<br/>CLI]
        PIPE[Paquete licitaciones/<br/>etapas del pipeline]
        DB[(SQLite<br/>data/licitaciones.db)]
        RAW[(Caché en disco<br/>data/raw · data/docs)]
        OUT[output/<br/>Excel · Markdown · JSON]
        PUB[public/data/<br/>JSON + Excel por fecha]
    end
    subgraph GitHub
        REPO[Repositorio<br/>pliegos-ai]
        GHA[GitHub Actions<br/>pages.yml]
        PAGES[GitHub Pages<br/>web estática]
    end
    USR((Usuario))

    CLI --> PIPE
    PIPE -- HTTP 1 req/s --> PLACSP
    PIPE -- descarga pliegos --> PLAT
    PIPE -- clasificar / extraer --> LLM
    PIPE <--> DB
    PIPE <--> RAW
    PIPE --> OUT
    PIPE --> PUB
    PUB -- git push --> REPO
    REPO --> GHA -- next build + check --> PAGES
    USR --> PAGES
    PAGES -- enlaces --> REPO
```

**Por qué en local:** PLACSP bloquea las IPs de nube; las descargas solo funcionan desde la máquina del usuario (o un
runner *self-hosted*). La web, en cambio, se compila y sirve en GitHub porque solo necesita los JSON ya generados.

## 2. Pipeline por etapas

Cada etapa es una función del orquestador (`licitaciones/orquestador.py`) con fronteras claras: lee de SQLite o de la
etapa anterior, escribe en SQLite y registra sus contadores en la tabla `runs`. Se pueden ejecutar todas en orden o una
sola con `--paso`.

```mermaid
flowchart TD
    A[1 · ingest<br/>ingest/placsp.py] -->|páginas ATOM validadas| B[2 · normalize<br/>normalize/codice.py]
    B -->|Licitacion · upsert + dedupe| DB[(SQLite)]
    DB --> C[3 · filtrar<br/>filter/rules.py]
    C -->|incluir / descartar| D{¿dudosa?}
    D -- sí --> H[filter/llm_classifier.py<br/>Claude Haiku]
    D -- no --> DEC[(decisiones)]
    H --> DEC
    DEC -->|incluidas| E[4 · docs<br/>documents/locate.py<br/>documents/extract_text.py]
    E -->|texto por página| DP[(doc_paginas)]
    DP --> F[5 · extraer<br/>extract/pages.py → llm_extractor.py<br/>Claude Sonnet]
    F --> V[extract/validator.py<br/>citas + contraste XML]
    V --> EX[(extracciones)]
    EX --> G[6 · informe<br/>report/resultado.py · excel.py · markdown.py]
    G --> O[output/resultado_FECHA.json · .xlsx<br/>informe_FECHA.md]
    O --> W[7 · web<br/>publish/web_data.py]
    W --> P[public/data/FECHA/ · index.json]
```

| # | Paso (`--paso`) | Módulos | Entrada → salida | IA |
|---|---|---|---|---|
| 1-2 | `ingest` | `ingest/placsp.py`, `normalize/codice.py` | Feeds ATOM / ZIP mensual → tabla `licitaciones` (+ `lotes`) | No |
| 3 | `filtrar` | `filter/rules.py`, `filter/llm_classifier.py` | Candidatas del día → tabla `decisiones` | Haiku, solo dudosas |
| 4 | `docs` | `documents/locate.py`, `documents/extract_text.py` | Incluidas → `documentos` + `doc_paginas` (PDF, DOCX, HTML, OCR) | No |
| 5 | `extraer` | `extract/pages.py`, `extract/llm_extractor.py`, `extract/validator.py` | Páginas → `extracciones` (4 bloques validados) | Sonnet |
| 6 | `informe` | `report/resultado.py`, `report/excel.py`, `report/markdown.py` | SQLite → `ResultadoDia` → JSON, Excel, Markdown | No |
| 7 | `web` | `publish/web_data.py` | `output/` → `public/data/` + `index.json` | No |
| — | `informe-runs` | `report/runs.py` | Tabla `runs` → tiempos, tokens y coste en consola | No |

### 2.1 Ingesta (`ingest/placsp.py`)

- **Fuentes** (`config.yaml → fuentes`): 643 (PLACSP), 1044 (plataformas autonómicas agregadas) y 1143 (contratos
  menores, solo se cuentan, S4).
- **Modos**: `feed` (ATOM paginado siguiendo `rel=next` hasta pasar `fecha − margen_dias`), `zip` (ZIP mensual
  `<feed>_AAAAMM.zip`) y `auto` (ZIP del mes + feed vivo solo para lo posterior al ZIP).
- **Protecciones**: 1 petición/s (`Limitador`), reintentos con espera exponencial en 429/5xx/red, `User-Agent` propio
  (el de `requests` provoca un HTML «Request Rejected» con estado 200), validación de cada página antes de cachearla
  (página truncada o ZIP roto → reintento), escritura atómica.
- **Caché**: `data/raw/<fuente>/<sha1(url)>.atom|zip`. Las páginas históricas no cambian y se cachean para siempre; la
  cabecera del feed y el ZIP del mes en curso se cachean solo durante el día.

### 2.2 Normalización (`normalize/codice.py`)

- Parser por **nombre local** de etiqueta (independiente de prefijos de namespace), lxml sin entidades ni red.
- Produce `Licitacion` (pydantic): expediente y su versión normalizada, órgano y NIF (solo `schemeName="NIF"`),
  importes, CPV (incluidos los de lotes), lotes, plazo en Europe/Madrid, criterios del XML, documentos enlazados y
  publicaciones (`ValidNoticeInfo` aplanado por tipo, medio y fecha).
- **Fecha de anuncio (S1)**: primera fecha `DOC_CN`; las posteriores son rectificaciones. Sin `DOC_CN`, primera
  publicación que no sea anuncio previo ni posterior a la licitación (`aproximada`); sin publicaciones, `updated`.
- Una página rota lanza `FeedInvalido`; una entrada rara se registra en `errores` sin tumbar la página.

### 2.3 Filtro (`filter/rules.py` + `filter/llm_classifier.py`)

Orden fijo (constitución III): **fecha → anulada → tipo de contrato → importe → temática**. Cada paso añade un motivo
en español a la `Decision`.

```mermaid
flowchart LR
    L[Licitación candidata] --> F{¿Anuncio DOC_CN<br/>el día X?}
    F -- no --> FD[descartar<br/>relevante solo si es<br/>rectificación o anuncio previo]
    F -- sí --> AN{¿Anulada?}
    AN -- sí --> AD[descartar]
    AN -- no --> IM{¿Importe sin IVA<br/>&lt; 70.000 €<br/>o lote TI que cumpla?}
    IM -- no --> ID[descartar · relevante]
    IM -- sí --> T{Temática}
    T -- CPV 72/48 --> INC[incluir]
    T -- palabra clave TI<br/>sin CPV TI --> DUD[dudoso → Haiku]
    T -- negativa o nada --> TD[descartar]
    DUD -- relevante o confianza baja --> INC
    DUD -- no relevante con confianza ≥ umbral --> ID
```

- **Temática (S5)**: CPV 72*/48* salvo `cpv_no_ti` (megafonía, acceso a internet); palabras clave en es/ca/eu/gl con
  coincidencia al inicio de palabra y plurales; negativas («plataforma elevadora», «dominio público»…).
- **`senal_ti`**: marca los descartes con indicio TI que tienen sentido para el día; van a «Descartes relevantes».
- **Haiku**: lotes de 20 dudosas por llamada, salida estructurada `{relevante, confianza, motivo}`. Ante la duda, sin IA
  o si la API falla, se incluye (principio V).

### 2.4 Documentos (`documents/`)

- **Localización**: PCAP → PPT → cuadro de características → anexos de criterios desde el XML; si no hay pliegos enlazados, la ficha oficial (S10).
- **Descarga**: caché `data/docs/<expediente_norm>/<sha1(url)>.<ext>`, tipo detectado por contenido (PDF, DOCX, HTML).
- **Texto por página**: pdfplumber + tablas serializadas en Markdown; OCR Tesseract `spa` si una página tiene menos de
  50 caracteres (opcional: si Tesseract no está instalado, se avisa y se sigue). DOCX y HTML se trocean en «páginas».
- Caché en `doc_paginas`: la segunda vez no se vuelve a extraer.

### 2.5 Extracción y validación (`extract/`)

```mermaid
sequenceDiagram
    participant O as orquestador
    participant P as pages.py
    participant X as llm_extractor.py
    participant C as llm/client.py
    participant M as Claude Sonnet
    participant V as validator.py
    O->>P: páginas (DOC, pág) → texto
    P-->>O: selección por bloque (o el pliego entero si &lt; 80 págs.)
    O->>X: licitación + páginas marcadas [DOC=PCAP pág=8]
    X->>C: system estable + contexto XML + páginas, esquema = extraccion.schema.json
    alt en caché (llm_cache)
        C-->>X: respuesta guardada, coste 0
    else
        C->>M: petición con salida estructurada
        M-->>C: JSON con valor + cita + documento + página
        C-->>X: datos, tokens, coste
    end
    X-->>O: ExtraccionPliegos
    O->>V: validar(citas, páginas)
    V-->>O: campos fallidos → "No verificado"
    O->>V: contrastar(pliego, XML)
    V-->>O: discrepancias (importes > 1 €, cierre)
    O->>O: guardar Extraccion (es_ti=false → excluida_por_pliego)
```

- **Validador determinista**: normaliza (tildes, guiones, comillas, cortes de línea) y busca la cita en la página ±1;
  si no es literal, admite `rapidfuzz.partial_ratio ≥ 90`. La fórmula de precio y la baja temeraria deben ser
  literales también en el valor; un importe debe aparecer en su propia cita.

## 3. Capa de IA (`llm/client.py`)

Única puerta a los modelos. Las etapas llaman a `ClienteLlm.llamar(modelo, system, contenido, esquema, max_tokens,
effort)` y no saben qué proveedor hay detrás.

| Aspecto | Comportamiento |
|---|---|
| Proveedor | `llm.proveedor`: `openrouter` (por defecto, `OPENROUTER_API_KEY`) o `anthropic` (SDK oficial, `ANTHROPIC_API_KEY`) |
| Modelos | `claude-haiku-5-5` (dudosas) y `claude-sonnet-5-5` (pliegos); en OpenRouter se traducen a `anthropic/claude-*-5.5` |
| Formato | Salida estructurada con JSON Schema (`response_format` en OpenRouter, `output_config.format` en Anthropic) |
| Caché propia | Tabla `llm_cache`, clave = hash(modelo, system, contenido, esquema, max_tokens, effort): repetir no paga |
| Caché del proveedor | `cache_control` en el system prompt (estable y al principio; lo variable al final) |
| Modo sin IA | `--sin-ia`: sirve lo cacheado; si falta, devuelve `None` y la etapa sigue con su política (incluir / pendiente) |
| Errores | Rechazo → `LlmRechazo`, corte por `max_tokens` → `LlmTruncada`, JSON inválido → `LlmSalidaInvalida`; no se cachean, sus tokens sí se cuentan |
| Coste | `usage.cost` de OpenRouter o precios de `config.yaml`; se acumula por modelo y se vuelca en `runs` |

## 4. Datos

### 4.1 Base de datos (SQLite, `licitaciones/db.py`)

```mermaid
erDiagram
    licitaciones ||--o{ lotes : tiene
    licitaciones ||--o{ decisiones : "una por fecha"
    licitaciones ||--o{ documentos : enlaza
    documentos ||--o{ doc_paginas : "texto por página"
    licitaciones ||--o| extracciones : "4 bloques"
    licitaciones {
        int id PK
        text expediente_norm "UNIQUE con clave_organo"
        text clave_organo "NIF o nombre normalizado"
        text fecha_anuncio_licitacion
        text updated_dia "día en Europe/Madrid"
        text datos "JSON completo del modelo"
    }
    decisiones {
        int licitacion_id FK
        text fecha_objetivo "UNIQUE con licitacion_id"
        text estado "incluir | descartar | dudoso"
        text motivos "JSON"
        int senal_ti
    }
    documentos {
        int id PK
        int licitacion_id FK
        text tipo "PCAP | PPT | ANEXO | OTRO"
        text url "UNIQUE con licitacion_id"
        text estado "ok | error | no_publicado"
    }
    doc_paginas {
        int documento_id FK
        int pagina "PK con documento_id"
        text metodo "pdfplumber | ocr | docx | html"
    }
    extracciones {
        int licitacion_id PK
        text datos "ExtraccionPliegos JSON"
        text no_verificado
        text discrepancias
    }
    runs {
        int id PK
        text fecha_objetivo
        text contadores "JSON por paso"
        real coste_eur
        text errores "JSON"
    }
    llm_cache {
        text hash PK
        text respuesta_json
    }
```

- Cada licitación guarda columnas para consultar y el **JSON completo** del modelo para reconstruirla sin pérdidas.
- **Dedupe (S7)**: `UNIQUE(expediente_norm, clave_organo)`; se conserva la versión con `updated` más reciente y se
  unen las `fuentes`. SQLite en modo WAL para miles de upserts por ejecución.
- **Candidatas del día**: anuncio, cualquier publicación o `updated` ese día en Europe/Madrid.

### 4.2 Contratos y modelos compartidos

- `licitaciones/models.py` (pydantic) es la **fuente única** de tipos. Un test garantiza que `ExtraccionPliegos`
  coincide con [`contracts/extraccion.schema.json`](./contracts/extraccion.schema.json), el formato exigido a Sonnet.
- `ResultadoDia` es el resultado publicado. `python tasks.py tipos` genera desde él `lib/types.ts` (web) y
  [`contracts/resultado.schema.json`](./contracts/resultado.schema.json); un test avisa si `types.ts` se desactualiza.

### 4.3 Archivos

| Ruta | Contenido | En git |
|---|---|---|
| `data/raw/`, `data/docs/`, `data/licitaciones.db` | Caché de feeds y pliegos, base de datos | No |
| `output/` | `resultado_<fecha>.json`, `resultado_<fecha>.xlsx`, `informe_<fecha>.md` | Sí (entregables) |
| `public/data/` | `index.json` y `<fecha>/resultado.json` + `.xlsx` para la web | Sí |
| `logs/` | Logs de ejecución | No |

## 5. Web de resultados (Next.js en la raíz)

```mermaid
flowchart LR
    PD[public/data/<br/>index.json · FECHA/resultado.json] -->|fs en build| LD[lib/data.ts]
    LT[lib/types.ts<br/>generado] --- LD
    LD --> H["/ portada<br/>resultados de la última fecha"]
    LD --> FE["/[fecha]<br/>fechas anteriores"]
    LD --> FI["/[fecha]/[expediente]<br/>ficha con 4 bloques y citas"]
    LD --> DE["/[fecha]/descartes"]
    LD --> ME["/metodologia"]
    H & FE --> RD[components/ResultadosDia.tsx]
    RD --> TT["components/TablaLicitaciones.tsx<br/>(use client) TanStack Table"]
```

- **Exportación estática** (`output: 'export'`, `trailingSlash`, `images.unoptimized`, `basePath` desde
  `NEXT_PUBLIC_BASE_PATH`): `next build` genera `out/`. Sin API routes, middleware ni Cache Components (incompatible
  con `dynamicParams`, ver plan.md → Desviaciones).
- **Server Components** por defecto; solo la tabla (búsqueda y orden) es componente de cliente.
- Rutas dinámicas con `generateStaticParams` y `dynamicParams = false`. Sin datos, generan un único parámetro
  `pendiente` y la portada muestra «Resultados pendientes de ejecución».
- Nunca se publican datos de ejemplo: `web_data.py` los rechaza y `lib/data.ts` los filtra.
  `python tasks.py web-ejemplo` compila con el fixture en una carpeta temporal (`PLIEGOS_DATOS_DIR`).
- Estados visuales: «No verificado» en ámbar, discrepancias en rojo, pliegos pendientes y botones a GitHub, Excel y JSON.

## 6. Configuración

```mermaid
flowchart LR
    D[Valores por defecto<br/>licitaciones/config.py] --> Y[config.yaml] --> S["--set clave=valor<br/>y --modo (CLI)"] --> C[Config]
    E[.env<br/>OPENROUTER_API_KEY<br/>ANTHROPIC_API_KEY] --> C
```

- `config.yaml`: fuentes, ingesta, filtro (supuestos S1–S11), LLM (proveedor, modelos, precios), documentos,
  validador y rutas. Claves desconocidas o valores inválidos fallan al cargar.
- `.env`: solo secretos. `Config.supuestos()` imprime S1–S11 con el valor activo en cada informe.

## 7. Operación y despliegue

| Qué | Dónde | Cómo |
|---|---|---|
| Pipeline diario | Máquina local | `python pipeline.py` (sin `--fecha` = ayer en Madrid); Programador de tareas, cron o `diario.yml` en runner *self-hosted* ([docs/ejecucion-diaria.md](../docs/ejecucion-diaria.md)) |
| Publicación de datos | Máquina local → GitHub | `--paso web` + `git push` de `public/data/` (y `output/`) |
| Compilación y despliegue web | GitHub Actions `pages.yml` | En cada push a `main` con cambios en la web o en `public/`: `npm ci → next build → npm run check → deploy-pages` |
| Auditoría | Consola | `--paso informe-runs`: duración, tokens Haiku/Sonnet, coste y errores por ejecución |

### Idempotencia y cachés

| Etapa | Qué se cachea | Efecto de repetir la fecha |
|---|---|---|
| ingest | Páginas ATOM / ZIP en `data/raw/` | 0 descargas de páginas históricas; upsert sin duplicados |
| filtrar | Decisiones por (licitación, fecha); respuestas de Haiku en `llm_cache` | Mismas decisiones, 0 llamadas nuevas |
| docs | PDFs en `data/docs/`; texto en `doc_paginas` | 0 descargas, 0 extracciones |
| extraer | Respuestas de Sonnet en `llm_cache` | 0 llamadas nuevas; se vuelve a validar (barato) |
| informe / web | — | Archivos regenerados con el mismo contenido |

### Resiliencia

- Un documento roto, una entrada ilegible o un error de la API **no paran el lote**: se registran en `runs.errores`
  (y en el log) y la etapa continúa. El código de salida es 1 si hubo errores.
- Descargas validadas antes de cachear: la caché nunca guarda páginas truncadas ni rechazos HTML.

## 8. Calidad

- **Tests** (`python tasks.py test`, ~245): parser, filtros, dedupe y validador escritos antes que el código
  (principio VI) sobre **fixtures reales** de PLACSP y pliegos reales; HTTP con `responses` y LLM con respuestas
  grabadas o SDK falso: **ningún test usa la red**.
- **Lint**: `ruff` (check + format) y `mypy --strict` en todo el paquete; ESLint en la web; `npm run check` comprueba
  todos los enlaces internos del sitio exportado.

## 9. Evolución a SaaS (no implementado)

Las fronteras por etapa permiten migrar sin reescribir la lógica de dominio (`filter/`, `normalize/`,
`extract/validator.py` son funciones puras):

```mermaid
flowchart LR
    SCH[Planificador] --> Q[(Cola · Redis)]
    Q --> W1[worker ingest] & W2[worker docs] & W3[worker extraer]
    W1 & W2 & W3 --> PG[(Postgres)]
    PG --> API[FastAPI<br/>/licitaciones · /runs]
    API --> UI[Panel interno<br/>me presento / descarto<br/>perfil de empresa · alertas]
```

- SQLite → Postgres (mismo esquema y claves únicas), etapas → workers con cola, `pipeline.py` → planificador.
- API FastAPI y panel con perfil de empresa (CPV, importes, solvencia) para puntuar el encaje y enviar alertas.
