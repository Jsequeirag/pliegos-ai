# Análisis de requisitos (2026-11-28)

Revisión de `constitution.md`, `spec.md`, `plan.md`, `data-model.md`, `contracts/extraccion.schema.json`,
`tasks.md` y `entregables.md` antes de empezar T001. Resolver las **preguntas abiertas** antes de las tareas
afectadas; cada respuesta se anota en `spec.md` §2 (nuevo supuesto) o en `plan.md` → "Desviaciones".

## Contexto de plazo
- Hoy 28/11/2026; entrega **viernes 5/12/2026 23:59**: 7 días para ~45 tareas.
- Ruta mínima de `tasks.md` (Fases 0-4b + 7). Candidatos a recortar si falta tiempo: OCR (T032 parcial),
  Fase 5 (ejecución diaria, solo documentarla), Fase 6, modo ZIP (si el feed vivo cubre el 24/11).
- Publicar pronto la web "pendiente" (T045 + T047 + T049c) para tener la URL.

## Reglas de negocio resueltas según el enunciado (2026-11-28)
Definidas a partir de `enunciado.md` y ya escritas en `spec.md` §2:
1. **Tipo de contrato → S9:** no se filtra por tipo; servicios, suministros (software, CPV 48) y mixtos entran.
   T028 corregido.
2. **Contratos menores → S4:** excluidos (sin licitación, pliegos ni cierre), pero se cuentan los menores TI < 70k
   del día y se dice en el informe y el README.
3. **Fecha sin DOC_CN → S1:** fallback a la primera publicación no DOC_PIN ni rectificación, o al primer `updated`;
   se marca `fecha_fuente=aproximada` (campo nuevo en `data-model.md`) y entra con aviso.
4. **Ficha oficial → S10 + constitución 1.0.1:** leer la ficha de PLACSP o de la plataforma autonómica enlazada es
   fuente oficial; los buscadores de terceros siguen prohibidos.
5. **Con/sin IVA → S11:** se aplica S2 (sin IVA) y lo dudoso por importe va a Descartes.

## Preguntas técnicas (resueltas por José el 2026-11-28, ver `plan.md` → Desviaciones)
5. **Repo / basePath:** repo público propio `pliegos-ai`, `NEXT_PUBLIC_BASE_PATH=/pliegos-ai`.
6. **Herramientas en Windows:** `tasks.py` (`python tasks.py test|lint|run`) en lugar de `make`/`just`.
7. **Prototipo:** no existe; parser CODICE, URLs y keywords se escriben desde cero (T020–T022).
8. **Python:** `requires-python >= 3.11`; en local se usa el 3.12 instalado.

## Huecos e incoherencias detectadas
### Contrato IA (`extraccion.schema.json`)
- **El validador comprueba la cita, no el valor.** Un importe con `valor=45000` y cita "45.000,00 €" se verifica,
  pero si el LLM pone `valor=54000` con la misma cita también pasaría. Añadir: parsear el número de la cita y
  compararlo con `valor` (y lo mismo para la fecha de cierre).
- `que_piden.resumen` y `es_ti.motivo` no llevan cita, y el principio II dice "cada campo con cita". Aclarar que
  el resumen es texto libre (anclado por `que_piden.objeto`, que sí lleva cita) o añadir cita.
- `cierre.fecha_hora` es texto libre: para contrastar con `fin_plazo_xml` (FR-043) conviene pedir ISO 8601
  en `valor` y dejar el literal en `cita`.
- No hay datos por lote en `cuanto_pagan`, aunque S3 admite inclusión por lote. Si una licitación entra
  `por_lote=true`, los importes del pliego pueden mezclar lotes.
- Comprobar con la documentación actual de structured outputs que el schema es compatible (tipos `["string","null"]`
  combinados con `enum` que incluye `null`, `additionalProperties: false`, `$ref`). El plan afirma que en
  `claude-sonnet-5-5` no se puede forzar `tool_choice`: verificarlo también (skill `claude-api`).

### Modelo de datos
- `UNIQUE(expediente_norm, organo_nif)` con `organo_nif` NULL: en SQLite los NULL no chocan entre sí, así que
  habría duplicados. Usar una columna derivada `organo_clave` = NIF o, si falta, nombre normalizado, y poner el
  UNIQUE sobre ella.
- El NIF puede venir con formatos distintos en 643 y 1044 (guiones, prefijo `ES`): normalizarlo también.

### Coste y tiempo (NFR-01, NFR-02)
- Objetivo < 2 €/día con Sonnet leyendo hasta ~60 páginas por candidata. Estimar con precios actuales (skill
  `claude-api`) y el nº real de candidatas del 24/11 tras T027; si no cuadra, bajar el límite de páginas o usar
  prompt caching / batch.

### Web
- `next.config.ts` del scaffold activa `cacheComponents`, `partialPrefetching` y `experimental.agentFeedback`;
  T045 necesita `output: 'export'`. Comprobar en `node_modules/next/dist/docs/` si son compatibles; si no, quitarlos.
- Con el pipeline Python en la misma raíz: añadir `.venv/`, `data/`, `output/` a `globalIgnores` de ESLint y
  revisar el `include` de `tsconfig.json`; fusionar los `.gitignore` de Node y Python en T001.

## Contraste con el enunciado literal (`enunciado.md`)
- **Lo que se evalúa es la lista del 24/11 y los 4 bloques.** El enunciado no pide ejecución diaria, SaaS ni Excel;
  la web y el vídeo los pide el formulario (`entregables.md`). Prioridad: recall y exactitud del listado del 24/11 >
  calidad de los 4 bloques > web > lo demás (Fases 5-6 se pueden documentar en vez de implementar).
- **Todos los campos pedidos están cubiertos** por la spec (expediente, órgano, título, enlace + 4 bloques).
  La spec añade valor estimado, citas y "No verificado": suman, no restan.
- Las reglas de negocio ambiguas del enunciado (tipo, menores, fecha, IVA) quedan resueltas arriba y en `spec.md` §2.

## Siguiente paso
Responder las preguntas técnicas 5-7 y empezar **T001** (estructura Python en la raíz junto a Next, `pyproject.toml`,
`.gitignore` combinado, `.env.example`).

## Hallazgos en datos reales (T020, 2026-11-28)
Del análisis de ~1.600 entradas reales de los feeds 643 y 1044 (ver `tests/fixtures/codice/README.md`):
1. **No hay código de rectificación.** Una rectificación es otro `ValidNoticeInfo` con `NoticeTypeCode=DOC_CN`, o otra
   `IssueDate` dentro del mismo, posterior a la primera. → S1: `fecha_anuncio_licitacion` = la **primera** fecha DOC_CN
   (cualquier medio); si el día X solo coincide con una DOC_CN posterior, es rectificación → Descartes. Afecta a T022/T024.
2. **El identificador del órgano no siempre es NIF.** `PartyIdentification/ID@schemeName` puede ser `NIF`, `DIR3` o
   `ID_OC_PLAT` (autonómicas). `organo_nif` debe tomarse solo del `schemeName="NIF"`; si no hay, `None` (la dedupe usa
   el nombre normalizado). Tomar el primero mezclaría NIF con DIR3 (pasa en `643_ti_dir3_antes_que_nif_mayor70k.xml`). Afecta a T022.
3. **Páginas truncadas.** Una página del 643 llegó cortada con HTTP 200 (sin `</feed>`). La ingesta debe validar que la
   página se parsea completa antes de cachearla y reintentar si no. Afecta a la ingesta (T027).
4. **Otros códigos de aviso** vistos: `DOC_CD` (pliegos), `DOC_CAN_ADJ`, `DOC_FORM`, `DOC_MOD`, `DOC_PIN`, `DOC_PIN_RTL`,
   `ANUL_CN`, `DESISTIMIENTO`. El 1044 incluye `at:deleted-entry` (tombstones).
5. **"Licencia" es ambigua:** "licencia de uso/ocupación del dominio público" (CPV 55) no es TI. Afinar keywords en T023.
6. La URL del feed de menores (1143) responde: verificada. Los `rel=next` apuntan a `contrataciondelestado.es`.
7. **Prueba de humo del parser (T022)** sobre ~1.900 entradas reales (643 págs. 1, 2, 4, 5; 1044; 1143): 0 errores de
   lectura, la página truncada da `FeedInvalido`. El **643 trae NIF en el 100 %** de entradas y el **1044 en ninguna**
   (solo `ID_OC_PLAT`): un duplicado entre ambos feeds solo se detecta por nombre de órgano normalizado. Un 9–19 % de
   entradas queda sin fecha de anuncio: todas son solo adjudicación/formalización (RES/ADJ), anuncio previo (PRE) o
   desistimiento, es decir, no son licitaciones anunciadas.
8. **Cortafuegos de PLACSP (T025).** Con el `User-Agent` por defecto de `requests` (`python-requests/…`) PLACSP
   responde **200 con una página HTML "Request Rejected"**. Se envía siempre el `User-Agent` de la config y cualquier
   respuesta HTML se trata como error (no se cachea ni se reintenta). El **ZIP del mes en curso existe** (noviembre:
   182 MB, 115 páginas, 57.389 versiones de entradas del 30/10 al 27/11 20:11, 44 s en leerse; 453 versiones con
   anuncio DOC_CN el 24/11). El modo `auto` solo recorre el feed vivo desde el final del ZIP.

