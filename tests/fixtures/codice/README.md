# Fixtures CODICE reales (PLACSP)

Entradas reales de los feeds ATOM de datos abiertos de PLACSP, descargadas el **2026-11-28** desde la máquina local
(primera página de cada feed y páginas `rel=next` del 643). Cada archivo es un mini-feed: la raíz `<feed>` original con
sus namespaces y **una sola** `<entry>` (o `<at:deleted-entry>`) copiada sin modificar.

| Archivo | Feed | Expediente | Por qué |
|---|---|---|---|
| `643_ti_menor70k_con_nif.xml` | 643 | Aplicativo Registro Horario | Caso ideal: TI (CPV 72416000), 4.889,25 € sin IVA, `NIF`, PUB; DOC_CN 19/11 y rectificación 27/11 |
| `643_ti_con_lotes.xml` | 643 | SER/2026/0000006733 | TI con 2 lotes, total 147.428 € ≥ 70k → regla de lotes (S3) |
| `643_ti_dir3_antes_que_nif_mayor70k.xml` | 643 | C152/26G7283/2026 | El órgano trae `DIR3` **antes** que `NIF` (P1203200I): hay que elegir por `schemeName`, no el primero; CPV 72000000, 752.000 € (fuera por importe) |
| `643_ti_rectificada_boe.xml` | 643 | 2.25/04110.0305 | Varios `DOC_CN` (perfil + BOE) y varias `IssueDate` en el mismo aviso → rectificaciones |
| `643_falso_positivo_licencia.xml` | 643 | 1216/2026 | "Licencia de uso común del dominio público" (CPV 55410000), **DOC_CN del 24/11**: la palabra "licencia" no es TI |
| `1044_autonomica_ti_menor70k.xml` | 1044 | A/SUM-041805/2026 | Autonómica **sin NIF** (solo `ID_OC_PLAT`), licencias de software (CPV 72268000), 32.432,70 € |
| `1044_ti_rectificada_tres_doc_cn.xml` | 1044 | 6325 | SaaS (CPV 48000000) con `DOC_CN` el 18/10, 17/11 y 27/11 → original + 2 rectificaciones |
| `1044_anulada.xml` | 1044 | 8086_276841C | Estado `ANUL` y aviso `ANUL_CN` (S6) |
| `1044_solo_anuncio_previo.xml` | 1044 | F26.002CH | Solo `DOC_PIN` (anuncio previo), estado PRE, CPV 48820000 → no es "publicada" (S1) |
| `1044_tombstone.xml` | 1044 | — | `at:deleted-entry`: entrada eliminada del feed |

Hallazgos de estos datos: ver `specs/analisis-requisitos.md` → "Hallazgos en datos reales (T020)".
Para añadir más, usar entradas reales de PLACSP; nunca inventar XML.
