// Archivo generado por `python tasks.py tipos` desde licitaciones/models.py (ResultadoDia).
// No editar a mano: regenerar cuando cambien los modelos o specs/contracts/extraccion.schema.json.

export interface Baremo {
  criterios: CriterioBaremo[];
  formula_precio: Campo;
  baja_temeraria: Campo;
  total_puntos: number | null;
}

export interface Campo {
  valor: string | null;
  cita: string | null;
  documento: "PCAP" | "PPT" | "ANEXO" | "OTRO" | null;
  pagina: number | null;
}

export interface Cierre {
  fecha_hora: Campo;
  donde_presentar: Campo;
}

export interface CriterioBaremo {
  lote: string | null;
  criterio: string;
  tipo: "automatico" | "juicio_valor";
  puntos: number | null;
  como_se_calcula: string;
  cita: string | null;
  documento: "PCAP" | "PPT" | "ANEXO" | "OTRO" | null;
  pagina: number | null;
}

/** Criterio de adjudicación declarado en el XML (`AwardingCriteria`); apoyo al baremo. */
export interface CriterioXml {
  descripcion: string;
  tipo: string | null;
  puntos: number | null;
  lote: string | null;
}

export interface CuantoPagan {
  importe_sin_iva: Importe;
  importe_con_iva: Importe;
  valor_estimado: Importe;
  duracion: Campo;
  prorrogas: Campo;
  forma_pago: Campo;
}

export interface DescarteResultado {
  id: number;
  expediente: string;
  organo: string;
  titulo: string;
  enlace: string;
  importe_sin_iva: number | null;
  cpv: string[];
  motivo_descarte: string[];
}

/** Diferencia entre el dato del XML y el del pliego (p. ej. importe o fecha de cierre). */
export interface Discrepancia {
  campo: string;
  valor_xml: string | null;
  valor_pliego: string | null;
}

export interface EsTi {
  valor: boolean;
  motivo: string;
}

/** Salida estructurada de Sonnet por licitación. */
export interface ExtraccionPliegos {
  que_piden: QuePiden;
  cuanto_pagan: CuantoPagan;
  baremo: Baremo;
  cierre: Cierre;
  es_ti: EsTi;
  observaciones: string;
}

/** Una licitación incluida, con su decisión y (si se leyeron los pliegos) los 4 bloques. */
export interface FichaResultado {
  id: number;
  expediente: string;
  organo: string;
  organo_nif: string | null;
  titulo: string;
  enlace: string;
  fuentes: string[];
  tipo_contrato: string | null;
  fecha_publicacion: string | null;
  fecha_fuente: "doc_cn" | "aproximada" | null;
  importe_sin_iva: number | null;
  importe_con_iva: number | null;
  valor_estimado: number | null;
  importe_fuente: "presupuesto_sin_iva" | "valor_estimado" | null;
  cpv: string[];
  fin_plazo_xml: string | null;
  donde_presentar_xml: string | null;
  duracion_xml: string | null;
  prorroga_xml: string | null;
  por_lote: boolean;
  lotes_incluidos: string[];
  motivo_inclusion: string[];
  criterios_xml: CriterioXml[];
  documentos: RefDocumento[];
  extraccion: ExtraccionPliegos | null;
  modelo_extraccion: string | null;
  no_verificado: string[];
  discrepancias: Discrepancia[];
  excluida_por_pliego: boolean;
}

export interface Importe {
  valor: number | null;
  cita: string | null;
  documento: "PCAP" | "PPT" | "ANEXO" | "OTRO" | null;
  pagina: number | null;
}

export interface QuePiden {
  resumen: string;
  objeto: Campo;
}

/** Documento enlazado en el XML (`LegalDocumentReference`, `TechnicalDocumentReference`…). */
export interface RefDocumento {
  tipo: "PCAP" | "PPT" | "ANEXO" | "OTRO";
  nombre: string;
  url: string;
}

export interface ResumenResultado {
  candidatas: number;
  incluidas: number;
  con_pliegos_leidos: number;
  descartes_relevantes: number;
  menores_ti_del_dia: number | null;
  campos_no_verificados: number;
  coste_eur: number;
  tokens_haiku: number;
  tokens_sonnet: number;
}

export interface ResultadoDia {
  fecha: string;
  generado: string;
  es_ejemplo: boolean;
  supuestos: Record<string, string>;
  resumen: ResumenResultado;
  licitaciones: FichaResultado[];
  descartes: DescarteResultado[];
}

/** Entrada de public/data/index.json (una por fecha publicada). */
export interface EntradaIndice {
  fecha: string;
  generado: string;
  incluidas: number;
  descartes: number;
  con_pliegos_leidos: number;
  es_ejemplo: boolean;
}
