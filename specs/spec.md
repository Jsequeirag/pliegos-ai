# Especificación: Detección diaria de licitaciones TI con lectura de pliegos

- **Feature**: `001-licitaciones-diarias`
- **Estado**: Borrador para implementación
- **Creada**: 2026-11-28
- **Entrada original**: "Saca todas las licitaciones publicadas el 24 de noviembre de 2026 en España relacionadas con
  desarrollo web, software e inteligencia artificial, con un importe inferior a 70.000 €. Para cada licitación:
  número de expediente, órgano de contratación, título y enlace directo, y 4 bloques sacados de los pliegos
  (PCAP/PPT): Qué piden, Cuánto pagan, Baremo y Cierre."

---

## 1. Contexto y objetivo
Impulsax quiere un sistema que **cada día** detecte las licitaciones públicas españolas que encajan con su
negocio (desarrollo web, software, IA), lea los pliegos y entregue una ficha accionable por licitación para
decidir rápido a cuáles presentarse. El primer hito es el **reto práctico**: resultado completo y correcto para
el **24/11/2026**, que se comparará con la lista real de ese día.

## 2. Supuestos explícitos (decisiones de interpretación)
Cada supuesto es configurable y aparece impreso en el informe final.

| # | Supuesto | Valor por defecto | Configurable |
|---|----------|-------------------|--------------|
| S1 | "Publicada el día X" = fecha de publicación del **anuncio de licitación** (documento `DOC_CN` / `ValidNoticeInfo` con `NoticeTypeCode=DOC_CN`) en zona horaria Europe/Madrid. No cuenta la fecha `updated` del feed ni anuncios previos (DOC_PIN) ni rectificaciones posteriores. **Si no hay DOC_CN** (pasa en agregadas): se usa la primera publicación de `ValidNoticeInfo` que no sea DOC_PIN ni rectificación; si tampoco la hay, el `updated` de la primera versión vista de la entrada. Se marca `fecha_fuente=aproximada` y, si cae el día X, **entra** (principio V) con ese aviso en `motivo_inclusion`. Las del día X que solo son rectificación o anuncio previo van a Descartes con su motivo. | `DOC_CN` + fallback marcado | `filtro.fecha_tipo` |
| S2 | "Importe inferior a 70.000 €" = **presupuesto base de licitación sin IVA** (`TaxExclusiveAmount`) < 70.000. Si falta, se usa el valor estimado (`EstimatedOverallContractAmount`) y se marca `importe_fuente=valor_estimado`. | `presupuesto_sin_iva` | `filtro.campo_importe`, `filtro.importe_max` |
| S3 | Con lotes: entra si el **total** < 70k; si el total ≥ 70k pero algún lote TI < 70k, entra marcado `por_lote=true` con los lotes que cumplen. | total o lote | `filtro.permitir_lotes` |
| S4 | "España" = PLACSP (sindicación 643) **+ plataformas autonómicas agregadas** (sindicación 1044). **Contratos menores (1143) excluidos**: el enunciado pide "licitaciones publicadas" con bloques sacados de los pliegos (PCAP/PPT) y plazo de cierre, y un contrato menor no tiene licitación abierta, ni pliegos, ni cierre (se publica ya adjudicado). Para que el evaluador vea la decisión, el informe y el README indican cuántos contratos menores TI < 70k se publicaron el día X (conteo con el feed 1143, sin leer pliegos). | 643 + 1044 (+ conteo de 1143) | `fuentes` |
| S5 | "Relacionadas con desarrollo web, software e IA" = CPV 72\* (servicios TI) o 48\* (software) **o** palabras clave TI en título/objeto/lotes (es, ca, eu, gl). Casos dudosos (palabra clave sin CPV TI, o CPV TI de puro hardware/telecom) los decide Claude Haiku con motivo. | reglas + Haiku | `filtro.cpv_prefijos`, `filtro.keywords` |
| S6 | Se excluyen anuncios anulados/desistidos (`estado` ANUL) a la fecha de ejecución. | sí | `filtro.excluir_anuladas` |
| S7 | Dedupe: misma licitación en dos feeds = mismo (`expediente` normalizado + NIF órgano). Se conserva la versión con más documentos y se anota `fuentes=[...]`. | sí | — |
| S8 | Hora de cierre: la del XML (`TenderSubmissionDeadlinePeriod`). Si el pliego da otra, se muestran ambas y se marca `discrepancia_cierre=true`. | XML + pliego | — |
| S9 | **Tipo de contrato: no se filtra.** El enunciado dice "todas las licitaciones" relacionadas con web, software e IA, sin limitar el tipo. Entran servicios, suministros (licencias y productos de software, CPV 48) y mixtos; la temática (S5) es lo que decide. El tipo (`TypeCode`) se muestra en la ficha. | todos | `filtro.tipos_contrato` (vacío = todos) |
| S10 | **Documentos desde la ficha oficial.** Si el XML no enlaza PCAP/PPT, se leen de la ficha oficial de la licitación: la página de PLACSP o la de la plataforma autonómica a la que apunta el enlace de la entrada ATOM. Es fuente oficial (principio I); lo prohibido son buscadores o agregadores de terceros. Solo se sigue ese enlace, a 1 petición/s y con caché. | sí | `documentos.fallback_ficha` |
| S11 | **Importe con o sin IVA.** El enunciado no lo precisa; se aplica S2 (sin IVA). Por recall, las que superan 70k sin IVA pero cumplen otra lectura razonable (p. ej. valor estimado < 70k) van a Descartes con el motivo `importe` para revisión. | sin IVA + descartes | `filtro.campo_importe` |

## 3. Historias de usuario

### HU1 (P1) — Listado completo del día
**Como** responsable de licitaciones, **quiero** obtener todas las licitaciones TI < 70k publicadas un día concreto
**para** no perder ninguna oportunidad.

Aceptación:
1. **Dado** `--fecha 2026-11-24`, **cuando** ejecuto el pipeline, **entonces** obtengo la lista con expediente,
   órgano, título y enlace directo a la ficha PLACSP (o de la plataforma autonómica) de cada licitación.
2. **Dado** que una licitación aparece en 643 y 1044, **entonces** sale una sola vez.
3. **Dado** una licitación con anuncio el 23/11 y rectificación el 24/11, **entonces** NO sale (S1).
4. Cada fila incluye `motivo_inclusion` (p. ej. "CPV 72212000", "keyword 'portal web' + Haiku: sí").

### HU2 (P1) — Ficha con los 4 bloques de los pliegos
**Como** responsable, **quiero** para cada licitación un resumen extraído de PCAP/PPT **para** decidir sin abrir los PDFs.

Aceptación:
1. **Qué piden**: objeto y trabajos en 3-4 líneas.
2. **Cuánto pagan**: importe sin IVA, con IVA, valor estimado, duración, prórrogas, forma de pago.
3. **Baremo**: tabla `criterio | puntos | cómo se calcula`, incluyendo **fórmula literal del precio** y
   **criterio de anormalidad/baja temeraria** (literal o referencia normativa, p. ej. art. 85 RGLCAP).
4. **Cierre**: fecha y hora exacta + dónde se presenta (plataforma/URL, sobre electrónico, registro…).
5. Todo campo tiene `cita` + `documento` + `pagina`; si la cita no se verifica → "No verificado".
6. Si los pliegos no existen o no se pueden leer, la ficha se genera igual con datos XML y `estado_pliegos` explicativo.

### HU3 (P1) — Entregables legibles
**Quiero** un Excel y un informe Markdown **para** revisar y compartir.

Aceptación:
1. `output/licitaciones_<fecha>.xlsx` con hoja **Resumen** (una fila por licitación) y hoja **Baremos**
   (una fila por criterio), más hoja **Descartes** (señal TI pero fuera de filtro) y **Supuestos**.
2. `output/informe_<fecha>.md` con una sección por licitación y los 4 bloques, y una cabecera con supuestos,
   totales y coste IA.

### HU3b (P1) — Web pública de resultados (entregable principal del reto)
**Como** evaluador de Impulsax, **quiero** abrir un único enlace y ver los resultados en una web, con acceso al
repositorio de GitHub, **para** revisar el trabajo sin instalar nada ni abrir un Excel.

Aceptación:
1. Una URL pública (GitHub Pages del mismo repo, p. ej. `https://<usuario>.github.io/pliegos-ai/`) muestra:
   - **Portada**: fecha analizada, nº de licitaciones, importe total, supuestos aplicados (tabla S1–S11), coste IA,
     fecha y hora de generación, y botones a **GitHub (repo)**, **Excel** y **JSON**.
   - **Tabla de licitaciones** con búsqueda y orden (expediente, órgano, título, importe sin IVA, cierre) y enlace
     directo a la ficha oficial de cada una.
   - **Ficha por licitación** (página propia) con los 4 bloques: Qué piden, Cuánto pagan, Baremo (tabla
     criterio | puntos | cómo se calcula, fórmula de precio y baja temeraria) y Cierre; cada dato con su cita y
     página, y los "No verificado" resaltados.
   - **Descartes** (señal TI pero fuera de filtro) y **Metodología** (cómo funciona el pipeline, enlace a `specs/`
     y a la conversación con la IA).
2. La web es una app **Next.js** (App Router, TypeScript) con **exportación estática** (`output: 'export'`): sin
   servidor ni claves en producción. Lee en tiempo de build los JSON que deja el pipeline (`resultado_<fecha>.json`).
3. Se ve bien en móvil y escritorio, y se puede previsualizar en local (`npm run dev`).
4. Con varias fechas procesadas, la portada lista cada fecha y enlaza a su página (`/2026-11-24/`).
5. No contiene secretos ni PDFs de pliegos (solo enlaces a la fuente oficial).
6. Antes de la primera ejecución real, la web muestra un aviso "Resultados pendientes de ejecución" en lugar de datos inventados.

### HU4 (P2) — Ejecución diaria desatendida
**Quiero** que corra solo cada mañana **para** tener el listado al empezar el día.

Aceptación:
1. Sin `--fecha` usa "ayer" (Europe/Madrid).
2. Re-ejecutar el mismo día no duplica, ni repite descargas ni llamadas LLM (caché).
3. Ejemplo de cron y de GitHub Actions *self-hosted runner* (PLACSP bloquea IPs cloud).
4. Fallos parciales (un PDF roto) no paran el lote; se registran y el resumen los cuenta.

### HU5 (P3) — Auditoría y mejora
**Quiero** revisar descartes y coste **para** ajustar filtros.

Aceptación: tabla `descartes_relevantes` + log por ejecución (`runs`) con tiempos, tokens y coste.

## 4. Requisitos funcionales

**Ingesta**
- **FR-001** Descargar los feeds ATOM de PLACSP 643 y 1044 siguiendo `rel="next"` hasta cubrir la fecha objetivo
  (parar cuando `updated` mínimo de la página < fecha − margen configurable, por defecto 3 días).
- **FR-002** Alternativa `--modo zip`: descargar los ZIP mensuales del mes de la fecha.
- **FR-003** Guardar el XML crudo en `data/raw/<fuente>/` con nombre por hash (caché).
- **FR-004** Reintentos con backoff y User-Agent identificable; respetar ritmo (≥1 s entre peticiones).

**Normalización**
- **FR-010** Parsear CODICE por *local-name* (robusto a prefijos) a un modelo `Licitacion` (ver `data-model.md`).
- **FR-011** Para cada expediente quedarse con la **última versión** de la entrada (mayor `updated`).
- **FR-012** Calcular `fecha_anuncio_licitacion` desde `ValidNoticeInfo` (DOC_CN) y guardar todas las publicaciones.
- **FR-013** Persistir en SQLite con *upsert* por (`expediente_norm`, `organo_nif`).

**Filtrado**
- **FR-020** Filtro de fecha según S1.
- **FR-021** Filtro de importe según S2/S3.
- **FR-022** Filtro temático por reglas según S5, devolviendo `incluir | descartar | dudoso` + motivo.
- **FR-023** Los `dudoso` se envían a **Claude Haiku** (`claude-haiku-5-5`) con título, objeto, CPV y lotes;
  respuesta JSON `{relevante: bool, confianza: 0-1, motivo: str}`. Umbral de inclusión configurable (def. 0,5;
  ante la duda, incluir: principio V).
- **FR-024** Descartes con alguna señal TI → `descartes_relevantes`.

**Documentos**
- **FR-030** Localizar PCAP, PPT y anexos de criterios desde `LegalDocumentReference`,
  `TechnicalDocumentReference`, `AdditionalDocumentReference` y, si faltan, desde la página de la ficha.
- **FR-031** Descargar a `data/docs/<expediente>/` (caché por URL+hash).
- **FR-032** Extraer texto por página con **pdfplumber**; si una página tiene < 50 caracteres útiles, OCR
  (Tesseract `spa`) solo para esa página. Soportar también DOCX/HTML.
- **FR-033** Cachear texto por página (`doc_paginas`) para no re-extraer.

**Extracción con IA**
- **FR-040** Pre-seleccionar páginas relevantes por bloque con regex/keywords (importe, IVA, duración, prórroga,
  pago, criterios, fórmula, anormal/temeraria, plazo, presentación) para reducir tokens.
- **FR-041** Llamar a **Claude Sonnet** (`claude-sonnet-5-5`) con *structured outputs* (JSON Schema de
  `contracts/extraccion.schema.json`) pasando páginas numeradas. Cada campo = `{valor, cita, documento, pagina}`.
- **FR-042** Validador: normalizar (minúsculas, sin tildes, espacios colapsados) y comprobar que `cita` está en el
  texto de `documento/pagina` (o ±1 página). Si no → `valor="No verificado"`, campo añadido a `no_verificado`.
- **FR-043** Contrastar con XML: importes y fecha de cierre del pliego vs XML; discrepancias → flag.
- **FR-044** Si el LLM detecta que no es TI (falso positivo), marcar `excluida_por_pliego=true` con motivo
  (se muestra en Descartes, no en Resumen).
- **FR-045** Cachear respuesta LLM por hash(modelo + prompt + páginas).

**Salida**
- **FR-050** Excel con pandas/openpyxl: hojas Resumen, Baremos, Descartes, Supuestos (cabeceras fijas, filtros, ancho de columna).
- **FR-051** Informe Markdown por licitación con los 4 bloques y tabla de baremo.
- **FR-052** `output/resultado_<fecha>.json` con todo (para el futuro SaaS y para la web).
- **FR-053** Paso `--paso web` del pipeline (Python): copiar `output/resultado_<fecha>.json` y el Excel a
  `public/data/<fecha>/` y regenerar `public/data/index.json` (lista de fechas con contadores). No genera HTML.
- **FR-054** App Next.js en la raíz del repo con rutas estáticas: `/` (portada + lista de fechas), `/[fecha]` (tabla),
  `/[fecha]/[expediente]` (ficha), `/[fecha]/descartes`, `/metodologia`; todas generadas con `generateStaticParams`
  a partir de `public/data/`. URL del repo y `basePath` desde variables `NEXT_PUBLIC_REPO_URL` y `NEXT_PUBLIC_BASE_PATH`.
- **FR-055** Publicación: workflow `.github/workflows/pages.yml` que, en cada push a `main` que cambie archivos de la web,
  ejecuta `npm ci && npm run build` y despliega `out/` en GitHub Pages (`actions/upload-pages-artifact` +
  `actions/deploy-pages`). Alternativa: Vercel conectado al repo (raíz por defecto). Los datos se generan en local; la nube
  solo compila y publica.

**Operación**
- **FR-060** CLI: `python pipeline.py --fecha AAAA-MM-DD [--paso ingest|filtrar|docs|extraer|informe] [--sin-ia] [--forzar]`.
- **FR-061** Log estructurado + tabla `runs` (inicio, fin, contadores por paso, tokens, coste €).
- **FR-062** `--sin-ia`: todo funciona sin API key (Haiku → incluir dudosos; Sonnet → bloques con datos XML + "No verificado").

## 5. Requisitos no funcionales
- **NFR-01** Ejecución completa de un día típico (≤ 60 candidatas) en < 20 min en un portátil.
- **NFR-02** Coste IA objetivo < 2 € por día.
- **NFR-03** Corre en la máquina de José (Windows/macOS/Linux, Python ≥ 3.11). PLACSP bloquea IPs de nube:
  no depender de ejecución en cloud.
- **NFR-04** Sin secretos en el repo (`.env` con `ANTHROPIC_API_KEY`, en `.gitignore`).

## 6. Criterios de éxito (medibles)
- **SC-01 Recall**: ≥ 95 % de las licitaciones reales del 24/11/2026 que cumplen S1–S5 y S9 aparecen (validado con
  revisión manual de la hoja Descartes + búsqueda manual en PLACSP para ese día).
- **SC-02 Precisión**: ≥ 85 % de las filas de Resumen son realmente TI < 70k.
- **SC-03 Fidelidad**: 100 % de campos mostrados como verificados tienen cita localizable; 0 fórmulas parafraseadas.
- **SC-04 Completitud**: ≥ 80 % de las licitaciones con pliegos accesibles tienen los 4 bloques sin "No verificado" en importe, criterios y cierre.
- **SC-06 Web**: la URL pública carga en < 2 s, todas las licitaciones del Excel aparecen en la web con sus 4 bloques,
  0 enlaces rotos (comprobado con un test de enlaces), y el botón a GitHub abre el repo.
- **SC-05 Idempotencia**: segunda ejecución con la misma fecha → 0 llamadas LLM nuevas, mismas filas.

## 7. Fuera de alcance (v1)
Presentación automática de ofertas, alertas por email/Slack, dashboard con login y edición (la web v1 es Next.js exportada en estático, de solo lectura), multiusuario, histórico > 1 mes.
(Se describen en `plan.md` → Evolución a SaaS.)

## 8. Casos límite
- Licitación sin pliegos publicados aún → ficha con XML, `estado_pliegos="no publicados"`.
- PDF escaneado → OCR; si el OCR falla, "No verificado" + motivo.
- Criterios en un anexo distinto al PCAP → incluir anexos en la búsqueda.
- Fórmula como imagen → "No verificado (fórmula en imagen, ver pág. N)".
- Importe solo con IVA → calcular sin IVA solo si el pliego da el tipo; si no, "No verificado".
- Plataformas autonómicas cuyo enlace no es PLACSP → usar el enlace de la plataforma origen.
- Varias publicaciones DOC_CN (reanuncio) → usar la primera; anotar las demás.
