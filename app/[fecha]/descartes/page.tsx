import Link from "next/link";
import { Aviso } from "@/components/Ui";
import { euros, fechaLarga, fechasParaRutas, leerResultado } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return fechasParaRutas();
}

export default async function Descartes(props: PageProps<"/[fecha]/descartes">) {
  const { fecha } = await props.params;
  const resultado = leerResultado(fecha);
  if (!resultado) {
    return <Aviso>Resultados pendientes de ejecución.</Aviso>;
  }

  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <Link href={`/${fecha}/`} className="text-sm text-sky-700 hover:underline">
          ← Licitaciones del día
        </Link>
        <h1 className="text-2xl font-bold tracking-tight">
          Descartes revisables · <span className="capitalize">{fechaLarga(fecha)}</span>
        </h1>
        <p className="max-w-3xl text-sm text-slate-600 dark:text-slate-300">
          Licitaciones con alguna señal de TI (CPV o palabra clave) que no entraron en la lista, con el motivo. Ante la
          duda el sistema incluye; aquí quedan las que no cumplen el importe, son rectificaciones o anuncios previos de
          ese día, o el clasificador descartó con alta confianza.
        </p>
      </div>
      <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
        <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
          <thead className="bg-slate-50 dark:bg-slate-900">
            <tr>
              {["Expediente", "Objeto", "Importe sin IVA", "Motivo"].map((c) => (
                <th key={c} scope="col" className="px-3 py-2 text-left font-semibold">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 bg-white dark:divide-slate-800 dark:bg-slate-950">
            {resultado.descartes.map((d) => (
              <tr key={d.id} className="align-top">
                <td className="px-3 py-2">
                  <a href={d.enlace} className="font-medium text-sky-700 hover:underline dark:text-sky-400">
                    {d.expediente}
                  </a>
                </td>
                <td className="px-3 py-2">
                  <span className="line-clamp-3">{d.titulo}</span>
                  <span className="text-xs text-slate-500">{d.organo}</span>
                </td>
                <td className="whitespace-nowrap px-3 py-2 tabular-nums">{euros(d.importe_sin_iva)}</td>
                <td className="px-3 py-2 text-slate-600 dark:text-slate-300">
                  {(d.motivo_descarte ?? []).filter((m) => !m.startsWith("anuncio de licitación")).join(" · ")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
