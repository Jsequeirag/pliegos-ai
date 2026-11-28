# Modelo de datos

## Entidades (pydantic → SQLite)

### Licitacion
| Campo | Tipo | Origen | Notas |
|---|---|---|---|
| id | int PK | — | |
| expediente | str | `ContractFolderID` | literal |
| expediente_norm | str | derivado | clave dedupe |
| organo | str | `LocatedContractingParty/Party/PartyName/Name` | |
| organo_nif | str? | `PartyIdentification/ID` | clave dedupe |
| dependencia | str? | `ParentLocatedParty` | jerarquía |
| titulo | str | `ProcurementProject/Name` | |
| enlace | str | ATOM `link@href` | ficha PLACSP o plataforma origen |
| id_entry | str | ATOM `id` | |
| fuentes | json list | — | `["643","1044"]` |
| updated | datetime | ATOM `updated` | última versión |
| estado | str | `ContractFolderStatusCode` | PUB, EV, ADJ, RES, ANUL… |
| tipo_contrato | str | `TypeCode` | servicios/suministros… |
| procedimiento | str | `ProcedureCode` | |
| importe_sin_iva | float? | `TaxExclusiveAmount` | presupuesto base |
| importe_con_iva | float? | `TotalAmount` | |
| valor_estimado | float? | `EstimatedOverallContractAmount` | |
| importe_fuente | str | derivado | `presupuesto_sin_iva` / `valor_estimado` |
| cpv | json list | `ItemClassificationCode` | incluye lotes |
| duracion_xml | str? | `PlannedPeriod/DurationMeasure` | |
| prorroga_xml | str? | `ContractExtension/OptionsDescription` | |
| fin_plazo_xml | datetime? | `TenderSubmissionDeadlinePeriod` | Europe/Madrid |
| presentacion_xml | str? | `SubmissionMethodCode` | 1 electrónica… |
| publicaciones | json list | `ValidNoticeInfo` | `[{tipo, fecha, medio}]` |
| fecha_anuncio_licitacion | date? | derivado (DOC_CN) | filtro S1 |
| fecha_fuente | str | derivado | `doc_cn` / `aproximada` (fallback de S1) |
| criterios_xml | json list | `AwardingCriteria` | apoyo al baremo |

### Lote
`licitacion_id, lote_id, nombre, importe_sin_iva, importe_con_iva, cpv[]`

### Decision (filtro)
`licitacion_id, fecha_objetivo, estado (incluir|descartar|dudoso→incluir/descartar), motivos[], llm_confianza?, llm_motivo?, por_lote, lotes_incluidos[]`

### Documento
`id, licitacion_id, tipo (PCAP|PPT|ANEXO|OTRO), nombre, url, sha1, ruta_local, mime, paginas, estado (ok|error|no_publicado), error?`

### DocPagina
`documento_id, pagina (1..n), texto, metodo (pdfplumber|ocr|docx|html), chars`

### Extraccion
Una por licitación; JSON validado contra `contracts/extraccion.schema.json`, más:
`modelo, tokens_in, tokens_out, coste_eur, no_verificado[], discrepancias[], excluida_por_pliego, creado`

### Run
`id, fecha_objetivo, inicio, fin, contadores (json por etapa), tokens_haiku, tokens_sonnet, coste_eur, errores (json)`

### LlmCache
`hash PK, modelo, respuesta_json, tokens_in, tokens_out, creado`

## Reglas de integridad
- UNIQUE(`expediente_norm`, `organo_nif`) en Licitacion (si `organo_nif` es NULL se usa `organo` normalizado).
- UNIQUE(`licitacion_id`, `fecha_objetivo`) en Decision.
- UNIQUE(`documento_id`, `pagina`) en DocPagina.
- Fechas almacenadas en ISO 8601 con zona; comparaciones de día en Europe/Madrid.
