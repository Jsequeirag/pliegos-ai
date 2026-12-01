import Link from "next/link";
import { IconoDescargar } from "@/components/Iconos";
import TablaLicitaciones, { type FilaTabla } from "@/components/TablaLicitaciones";
import { Aviso, Tarjeta, boton } from "@/components/Ui";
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

  return (
    <section className="space-y-6" aria-labelledby="titulo-resultados">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="space-y-1">
          <h2 id="titulo-resultados" className="text-xl font-semibold tracking-tight">
            {r.incluidas} licitaciones TI publicadas el {fechaLarga(fecha)}
          </h2>
          <p className="text-sm text-tenue">
            Actualizado el {new Date(resultado.generado).toLocaleString("es-ES", { timeZone: "Europe/Madrid" })}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href={`/${fecha}/descartes/`} className={boton.fantasma}>
            Ver {resultado.descartes.length} descartes
          </Link>
          <a href={conBase(`/data/${fecha}/resultado.json`)} className={boton.secundario}>
            <IconoDescargar /> JSON
          </a>
          {hayExcel(fecha) && (
            <a href={conBase(`/data/${fecha}/resultado.xlsx`)} className={boton.primario}>
              <IconoDescargar /> Descargar Excel
            </a>
          )}
        </div>
      </div>

      {resultado.es_ejemplo && <Aviso tipo="ambar">Datos de ejemplo: no son resultados reales.</Aviso>}
      {r.con_pliegos_leidos < r.incluidas && (
        <Aviso tipo="ambar">
          Pliegos leídos en {r.con_pliegos_leidos} de {r.incluidas} licitaciones. En las demás se muestran los datos
          estructurados del anuncio (XML) hasta completar la lectura.
        </Aviso>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Tarjeta titulo="Licitaciones TI" valor={r.incluidas} detalle="Importe < 70.000 € sin IVA" />
        <Tarjeta titulo="Candidatas revisadas" valor={r.candidatas.toLocaleString("es-ES")} detalle="Anuncios del día" />
        <Tarjeta titulo="Campos no verificados" valor={r.campos_no_verificados} detalle="Cita no hallada en el pliego" />
        <Tarjeta titulo="Contratos menores TI" valor={r.menores_ti_del_dia ?? "—"} detalle="Ese día (solo se cuentan, S4)" />
      </div>

      <TablaLicitaciones filas={filas} fecha={fecha} />
    </section>
  );
}
