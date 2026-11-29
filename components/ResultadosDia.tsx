import Link from "next/link";
import TablaLicitaciones, { type FilaTabla } from "@/components/TablaLicitaciones";
import { Aviso, Tarjeta } from "@/components/Ui";
import { conBase, fechaLarga, hayExcel, slug } from "@/lib/data";
import type { ResultadoDia } from "@/lib/types";

/** Resultados completos de un día: cifras, descargas y tabla con búsqueda. Se usa en la portada y en /[fecha]. */
export default function ResultadosDia({ resultado }: { resultado: ResultadoDia }) {
  const { fecha, resumen: r } = resultado;
  const filas: FilaTabla[] = resultado.licitaciones.map((f) => ({
    slug: slug(f),
    expediente: f.expediente,
    titulo: f.titulo,
    organo: f.organo,
    importe: f.importe_sin_iva ?? null,
    cierre: f.fin_plazo_xml ?? null,
    pliegos: f.excluida_por_pliego ? "excluida" : f.extraccion ? "leidos" : "pendientes",
    avisos: (f.no_verificado?.length ?? 0) + (f.discrepancias?.length ?? 0),
    porLote: f.por_lote ?? false,
  }));
  const boton = "rounded-lg border border-slate-300 bg-white px-3 py-1.5 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900";

  return (
    <section className="space-y-5">
      <div className="space-y-1">
        <h2 className="text-2xl font-bold tracking-tight">
          {r.incluidas} licitaciones TI publicadas el <span className="capitalize">{fechaLarga(fecha)}</span>
        </h2>
        <p className="text-sm text-slate-500">
          Generado el {new Date(resultado.generado).toLocaleString("es-ES", { timeZone: "Europe/Madrid" })}
        </p>
      </div>

      {resultado.es_ejemplo && <Aviso tipo="ambar">Datos de ejemplo: no son resultados reales.</Aviso>}
      {r.con_pliegos_leidos < r.incluidas && (
        <Aviso tipo="ambar">
          Pliegos leídos en {r.con_pliegos_leidos} de {r.incluidas} licitaciones. En las demás se muestran los datos
          estructurados del anuncio (XML) hasta completar la lectura.
        </Aviso>
      )}

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Tarjeta titulo="Licitaciones TI" valor={r.incluidas} detalle="< 70.000 € sin IVA" />
        <Tarjeta titulo="Candidatas revisadas" valor={r.candidatas.toLocaleString("es-ES")} />
        <Tarjeta titulo="Campos no verificados" valor={r.campos_no_verificados} />
        <Tarjeta titulo="Contratos menores TI" valor={r.menores_ti_del_dia ?? "—"} detalle="ese día (solo se cuentan, S4)" />
      </div>

      <div className="flex flex-wrap gap-3 text-sm">
        {hayExcel(fecha) && (
          <a href={conBase(`/data/${fecha}/resultado.xlsx`)} className={boton}>
            Descargar Excel
          </a>
        )}
        <a href={conBase(`/data/${fecha}/resultado.json`)} className={boton}>
          Descargar JSON
        </a>
        <Link href={`/${fecha}/descartes/`} className={boton}>
          Ver {resultado.descartes.length} descartes revisables
        </Link>
      </div>

      <TablaLicitaciones filas={filas} fecha={fecha} />
    </section>
  );
}
