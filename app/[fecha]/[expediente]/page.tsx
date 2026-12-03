import type { ReactNode } from "react";
import { IconoDocumento, IconoExterno } from "@/components/Iconos";
import {
  Aviso,
  CabeceraPagina,
  Dato,
  DatoImporte,
  Insignia,
  Panel,
  Seccion,
  SelloNoVerificado,
  boton,
} from "@/components/Ui";
import {
  PENDIENTE,
  TIPOS_CONTRATO,
  euros,
  fechaCorta,
  fechaHora,
  leerIndice,
  leerResultado,
  slug,
} from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  const params = leerIndice().flatMap((e) =>
    (leerResultado(e.fecha)?.licitaciones ?? []).map((f) => ({ fecha: e.fecha, expediente: slug(f) })),
  );
  return params.length > 0 ? params : [{ fecha: PENDIENTE, expediente: PENDIENTE }];
}

function Fila({ etiqueta, children }: { etiqueta: string; children: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 py-2.5">
      <dt className="text-sm text-tenue">{etiqueta}</dt>
      <dd className="text-right text-sm font-medium tabular-nums">{children}</dd>
    </div>
  );
}

/** El pliego da un plazo («15 días desde la publicación») en lugar de una fecha. */
function plazoRelativo(valor: string | null): boolean {
  return valor !== null && valor !== "No verificado" && !/\d{1,2}[/.-]\d{1,2}[/.-]\d{4}/.test(valor);
}

const CAMPOS_DISCREPANCIA: Record<string, string> = {
  importe_sin_iva: "el importe sin IVA",
  importe_con_iva: "el importe con IVA",
  valor_estimado: "el valor estimado",
  cierre: "la fecha de cierre",
};

const INDICE = [
  { id: "que-piden", texto: "Qué piden" },
  { id: "cuanto-pagan", texto: "Cuánto pagan" },
  { id: "baremo", texto: "Cómo se puntúa" },
  { id: "cierre", texto: "Cuándo cierra" },
  { id: "motivo", texto: "Por qué está en la lista" },
];

export default async function Ficha(props: PageProps<"/[fecha]/[expediente]">) {
  const { fecha, expediente } = await props.params;
  const resultado = leerResultado(fecha);
  const f = resultado?.licitaciones.find((l) => slug(l) === expediente);
  if (!resultado || !f) {
    return <Aviso>Resultados pendientes de ejecución.</Aviso>;
  }
  const e = f.extraccion;
  const documentos = (f.documentos ?? []).filter((d) => d.tipo === "PCAP" || d.tipo === "PPT");

  return (
    <article className="space-y-8">
      <CabeceraPagina
        migas={[
          { texto: "Resultados", href: "/" },
          { texto: fechaCorta(fecha), href: `/${fecha}/` },
          { texto: f.expediente },
        ]}
        titulo={f.titulo}
        descripcion={
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span>{f.organo}</span>
            {f.organo_nif && <span className="text-sm text-tenue">NIF {f.organo_nif}</span>}
            <Insignia tono="primario">
              <span className="font-mono">Exp. {f.expediente}</span>
            </Insignia>
          </p>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <aside className="space-y-4 lg:sticky lg:top-24 lg:order-2 lg:self-start">
          <Panel>
            <div className="border-b border-borde px-4 py-3">
              <p className="text-xs text-tenue">Importe sin IVA (anuncio)</p>
              <p className="mt-0.5 text-2xl font-semibold tabular-nums tracking-tight">{euros(f.importe_sin_iva)}</p>
              {f.por_lote && (
                <p className="text-xs text-tenue">Entra por lote {f.lotes_incluidos?.join(", ")}</p>
              )}
            </div>
            <dl className="divide-y divide-borde px-4">
              <Fila etiqueta="Publicada">
                {fechaCorta(f.fecha_publicacion)}
                {f.fecha_fuente === "aproximada" && <span className="block text-xs font-normal text-aviso">aproximada</span>}
              </Fila>
              <Fila etiqueta="Fin de plazo">{fechaHora(f.fin_plazo_xml)}</Fila>
              <Fila etiqueta="Tipo">{TIPOS_CONTRATO[f.tipo_contrato ?? ""] ?? f.tipo_contrato ?? "—"}</Fila>
              <Fila etiqueta="CPV">
                <span className="font-mono text-xs font-normal">{(f.cpv ?? []).join(", ") || "—"}</span>
              </Fila>
            </dl>
            <div className="space-y-2 border-t border-borde p-4">
              <a href={f.enlace} className={`${boton.primario} w-full`}>
                Ver ficha oficial <IconoExterno />
              </a>
              {documentos.length > 0 && (
                <div className="grid grid-cols-2 gap-2">
                  {documentos.map((d) => (
                    <a key={d.url} href={d.url} className={`${boton.secundario} w-full`}>
                      <IconoDocumento /> {d.tipo}
                    </a>
                  ))}
                </div>
              )}
            </div>
          </Panel>

          {e && (
            <nav aria-label="En esta ficha" className="hidden lg:block">
              <p className="px-3 pb-2 text-xs font-medium text-tenue">En esta ficha</p>
              <ul className="space-y-0.5 border-l border-borde">
                {INDICE.map((i) => (
                  <li key={i.id}>
                    <a
                      href={`#${i.id}`}
                      className="-ml-px block border-l border-transparent px-3 py-1 text-sm text-texto-2 hover:border-borde-fuerte hover:text-texto"
                    >
                      {i.texto}
                    </a>
                  </li>
                ))}
              </ul>
            </nav>
          )}
        </aside>

        <div className="min-w-0 space-y-5 lg:order-1">
          {resultado.es_ejemplo && <Aviso tipo="ambar">Datos de ejemplo: no son resultados reales.</Aviso>}
          {f.excluida_por_pliego && (
            <Aviso tipo="rojo">
              Leído el pliego, el objeto no es desarrollo web, software ni IA: {e?.es_ti.motivo}
            </Aviso>
          )}
          {(f.discrepancias ?? []).map((d) => {
            const esImporte = d.campo.startsWith("importe") || d.campo === "valor_estimado";
            const valor = (v: string | null) =>
              v === null ? "—" : esImporte && !Number.isNaN(Number(v)) ? euros(Number(v)) : v;
            return (
              <Aviso key={d.campo} tipo="rojo">
                Discrepancia en <strong>{CAMPOS_DISCREPANCIA[d.campo] ?? d.campo}</strong>: el anuncio (XML) dice{" "}
                {valor(d.valor_xml)} y el pliego {valor(d.valor_pliego)}.
              </Aviso>
            );
          })}

          {e ? (
            <>
              <Seccion id="que-piden" numero={1} titulo="Qué piden">
                <p className="text-[15px] leading-relaxed text-texto">{e.que_piden.resumen}</p>
                <dl>
                  <Dato etiqueta="Objeto según el pliego" campo={e.que_piden.objeto} />
                </dl>
              </Seccion>

              <Seccion id="cuanto-pagan" numero={2} titulo="Cuánto pagan">
                <dl className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
                  <DatoImporte
                    etiqueta="Presupuesto sin IVA"
                    importe={e.cuanto_pagan.importe_sin_iva}
                    xml={f.importe_sin_iva}
                  />
                  <DatoImporte
                    etiqueta="Presupuesto con IVA"
                    importe={e.cuanto_pagan.importe_con_iva}
                    xml={f.importe_con_iva}
                  />
                  <DatoImporte etiqueta="Valor estimado" importe={e.cuanto_pagan.valor_estimado} xml={f.valor_estimado} />
                  <Dato etiqueta="Duración" campo={e.cuanto_pagan.duracion} />
                  <Dato etiqueta="Prórrogas" campo={e.cuanto_pagan.prorrogas} />
                  <Dato etiqueta="Forma de pago" campo={e.cuanto_pagan.forma_pago} />
                </dl>
              </Seccion>

              <Seccion id="baremo" numero={3} titulo="Cómo se puntúa">
                <div className="overflow-x-auto rounded-md border border-borde">
                  <table className="min-w-full text-sm">
                    <thead className="bg-superficie-2">
                      <tr className="border-b border-borde text-left text-xs font-medium text-tenue">
                        <th className="px-3 py-2 font-medium">Criterio</th>
                        <th className="px-3 py-2 text-right font-medium">Puntos</th>
                        <th className="px-3 py-2 font-medium">Cómo se calcula</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-borde">
                      {e.baremo.criterios.map((c, i) => (
                        <tr key={i} className="align-top">
                          <td className="px-3 py-3">
                            <span className="font-medium">{c.criterio}</span>
                            {c.lote && <span className="text-xs text-tenue"> (lote {c.lote})</span>}
                            <span className="mt-1 block">
                              <Insignia tono={c.tipo === "automatico" ? "primario" : "neutro"}>
                                {c.tipo === "automatico" ? "Automático" : "Juicio de valor"}
                              </Insignia>
                            </span>
                          </td>
                          <td className="px-3 py-3 text-right font-semibold tabular-nums">{c.puntos ?? "—"}</td>
                          <td className="px-3 py-3 text-texto-2">
                            {c.como_se_calcula === "No verificado" ? <SelloNoVerificado /> : c.como_se_calcula}
                            {c.documento && (
                              <span className="mt-1 flex items-center gap-1 text-[11px] font-medium text-tenue">
                                <IconoDocumento tamano={12} />
                                {c.documento}
                                {c.pagina ? `, pág. ${c.pagina}` : ""}
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                    <tfoot className="border-t border-borde bg-superficie-2">
                      <tr>
                        <td className="px-3 py-2 text-xs font-medium text-tenue">Total</td>
                        <td className="px-3 py-2 text-right font-semibold tabular-nums">
                          {e.baremo.total_puntos ?? "—"}
                        </td>
                        <td className="px-3 py-2 text-xs text-tenue">puntos</td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
                <dl className="space-y-5">
                  <Dato
                    etiqueta="Fórmula del precio (literal)"
                    campo={e.baremo.formula_precio}
                    literal
                    vacio={
                      e.baremo.criterios.some((c) => c.tipo === "automatico")
                        ? "La fórmula no es texto en el PDF: ver «Cómo se calcula» en la tabla."
                        : undefined
                    }
                  />
                  <Dato etiqueta="Baja anormal o temeraria (literal)" campo={e.baremo.baja_temeraria} literal />
                </dl>
              </Seccion>

              <Seccion id="cierre" numero={4} titulo="Cuándo cierra">
                <dl className="grid gap-x-8 gap-y-6 sm:grid-cols-2">
                  <Dato
                    etiqueta="Fecha y hora"
                    campo={e.cierre.fecha_hora}
                    respaldo={f.fin_plazo_xml ? fechaHora(f.fin_plazo_xml) : null}
                    anuncio={plazoRelativo(e.cierre.fecha_hora.valor) ? fechaHora(f.fin_plazo_xml) : null}
                  />
                  <Dato etiqueta="Dónde presentar" campo={e.cierre.donde_presentar} respaldo={f.donde_presentar_xml} />
                </dl>
                {e.observaciones && (
                  <div className="rounded-md bg-superficie-2 px-3 py-2.5 text-xs leading-relaxed text-texto-2">
                    <span className="font-medium text-texto">Observaciones: </span>
                    {e.observaciones}
                  </div>
                )}
              </Seccion>
            </>
          ) : (
            <Aviso tipo="ambar">
              <p className="font-medium">Pliegos pendientes de lectura.</p>
              <p className="mt-1">
                Datos del anuncio: cierre {fechaHora(f.fin_plazo_xml)}
                {f.donde_presentar_xml ? ` · ${f.donde_presentar_xml}` : ""} · duración {f.duracion_xml ?? "—"}
                {f.prorroga_xml ? `, prórrogas: ${f.prorroga_xml}` : ""}.
              </p>
              {(f.criterios_xml ?? []).length > 0 && (
                <ul className="mt-2 list-disc pl-5">
                  {(f.criterios_xml ?? []).map((c, i) => (
                    <li key={i}>
                      {c.descripcion} {c.puntos != null && `(${c.puntos})`} {c.lote && `· lote ${c.lote}`}
                    </li>
                  ))}
                </ul>
              )}
            </Aviso>
          )}

          <Seccion id="motivo" titulo="Por qué está en la lista">
            <ul className="list-disc space-y-1 pl-5 text-texto-2 marker:text-borde-fuerte">
              {(f.motivo_inclusion ?? []).map((m, i) => (
                <li key={i}>{m}</li>
              ))}
            </ul>
            {(f.no_verificado ?? []).length > 0 && (
              <Aviso tipo="ambar">
                Campos no verificados (la cita no se encontró en el pliego): {f.no_verificado?.join(", ")}
              </Aviso>
            )}
          </Seccion>
        </div>
      </div>
    </article>
  );
}
