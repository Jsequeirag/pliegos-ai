import { IconoExterno } from "@/components/Iconos";
import { Aviso, CabeceraPagina } from "@/components/Ui";
import { euros, fechaCorta, fechaLarga, fechasParaRutas, leerResultado } from "@/lib/data";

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
      <CabeceraPagina
        migas={[
          { texto: "Resultados", href: "/" },
          { texto: fechaCorta(fecha), href: `/${fecha}/` },
          { texto: "Descartes" },
        ]}
        titulo={`${resultado.descartes.length} descartes revisables del ${fechaLarga(fecha)}`}
        descripcion={
          <p>
            Licitaciones con alguna señal de desarrollo web, software o IA (CPV o palabra clave) que no entraron en la lista, con el motivo. Ante la
            duda el sistema incluye; aquí quedan las que no cumplen el importe, son rectificaciones o anuncios previos de
            ese día, o el clasificador descartó con alta confianza.
          </p>
        }
      />
      <div className="overflow-hidden rounded-lg border border-borde bg-superficie shadow-xs">
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="bg-superficie-2">
              <tr className="border-b border-borde">
                {["Licitación", "Importe sin IVA", "Motivo del descarte"].map((c, i) => (
                  <th
                    key={c}
                    scope="col"
                    className={`px-4 py-2.5 text-xs font-medium text-tenue ${i === 1 ? "text-right" : "text-left"}`}
                  >
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-borde">
              {resultado.descartes.map((d) => (
                <tr key={d.id} className="align-top transition-colors hover:bg-superficie-2">
                  <td className="px-4 py-3.5">
                    <div className="min-w-[18rem] max-w-xl">
                      <a
                        href={d.enlace}
                        className="group inline-flex items-start gap-1 font-medium text-texto hover:text-primario-texto hover:underline"
                      >
                        <span className="line-clamp-2">{d.titulo}</span>
                        <IconoExterno tamano={13} className="mt-1 shrink-0 text-tenue" />
                      </a>
                      <p className="mt-1 text-xs text-tenue">
                        <span className="font-mono text-texto-2">{d.expediente}</span> · {d.organo}
                      </p>
                    </div>
                  </td>
                  <td className="whitespace-nowrap px-4 py-3.5 text-right font-medium tabular-nums">
                    {euros(d.importe_sin_iva)}
                  </td>
                  <td className="min-w-[16rem] px-4 py-3.5 text-texto-2">
                    {(d.motivo_descarte ?? []).filter((m) => !m.startsWith("anuncio de licitación")).join(" · ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
