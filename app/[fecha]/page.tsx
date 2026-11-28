import Link from "next/link";
import TablaLicitaciones, { type FilaTabla } from "@/components/TablaLicitaciones";
import { Aviso, Tarjeta } from "@/components/Ui";
import { conBase, fechaLarga, fechasParaRutas, hayExcel, leerResultado, slug } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return fechasParaRutas();
}

export default async function PaginaFecha(props: PageProps<"/[fecha]">) {
  const { fecha } = await props.params;
  const resultado = leerResultado(fecha);

  if (!resultado) {
    return (
      <Aviso>
        <p className="font-medium">Resultados pendientes de ejecución.</p>
      </Aviso>
    );
  }

  const r = resultado.resumen;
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
    <div className="space-y-6">
      <div className="space-y-1">
        <Link href="/" className="text-sm text-sky-700 hover:underline">
          ← Inicio
        </Link>
        <h1 className="text-2xl font-bold tracking-tight">
          Licitaciones TI publicadas el <span className="capitalize">{fechaLarga(fecha)}</span>
        </h1>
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
        <Tarjeta titulo="Licitaciones TI" valor={r.incluidas} />
        <Tarjeta titulo="Candidatas revisadas" valor={r.candidatas.toLocaleString("es-ES")} />
        <Tarjeta titulo="Campos no verificados" valor={r.campos_no_verificados} />
        <Tarjeta
          titulo="Contratos menores TI"
          valor={r.menores_ti_del_dia ?? "—"}
          detalle="publicados ese día (solo se cuentan, S4)"
        />
      </div>

      <div className="flex flex-wrap gap-3 text-sm">
        {hayExcel(fecha) && (
          <a href={conBase(`/data/${fecha}/resultado.xlsx`)} className="rounded-lg border border-slate-300 px-3 py-1.5 hover:bg-white dark:border-slate-700">
            Descargar Excel
          </a>
        )}
        <a href={conBase(`/data/${fecha}/resultado.json`)} className="rounded-lg border border-slate-300 px-3 py-1.5 hover:bg-white dark:border-slate-700">
          Descargar JSON
        </a>
        <Link href={`/${fecha}/descartes/`} className="rounded-lg border border-slate-300 px-3 py-1.5 hover:bg-white dark:border-slate-700">
          Ver {resultado.descartes.length} descartes revisables
        </Link>
      </div>

      <TablaLicitaciones filas={filas} fecha={fecha} />
    </div>
  );
}
