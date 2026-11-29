import Link from "next/link";
import { Aviso, Dato, DatoImporte, Seccion } from "@/components/Ui";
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

export default async function Ficha(props: PageProps<"/[fecha]/[expediente]">) {
  const { fecha, expediente } = await props.params;
  const resultado = leerResultado(fecha);
  const f = resultado?.licitaciones.find((l) => slug(l) === expediente);
  if (!resultado || !f) {
    return <Aviso>Resultados pendientes de ejecución.</Aviso>;
  }
  const e = f.extraccion;

  return (
    <article className="space-y-6">
      <div className="space-y-2">
        <Link href={`/${fecha}/`} className="text-sm text-sky-700 hover:underline">
          ← Licitaciones del {fechaCorta(fecha)}
        </Link>
        <p className="text-sm font-medium text-slate-500">{f.expediente}</p>
        <h1 className="text-2xl font-bold leading-snug tracking-tight">{f.titulo}</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">
          {f.organo}
          {f.organo_nif && <span className="text-slate-400"> · NIF {f.organo_nif}</span>}
        </p>
        <div className="flex flex-wrap gap-2 pt-1 text-sm">
          <a href={f.enlace} className="rounded-lg bg-sky-700 px-3 py-1.5 font-medium text-white hover:bg-sky-600">
            Ficha oficial
          </a>
          {(f.documentos ?? [])
            .filter((d) => d.tipo === "PCAP" || d.tipo === "PPT")
            .map((d) => (
              <a key={d.url} href={d.url} className="rounded-lg border border-slate-300 px-3 py-1.5 hover:bg-white dark:border-slate-700">
                {d.tipo}
              </a>
            ))}
        </div>
      </div>

      {resultado.es_ejemplo && <Aviso tipo="ambar">Datos de ejemplo: no son resultados reales.</Aviso>}
      {f.excluida_por_pliego && (
        <Aviso tipo="rojo">Leído el pliego, el objeto no es desarrollo web, software ni IA: {e?.es_ti.motivo}</Aviso>
      )}
      {(f.discrepancias ?? []).map((d) => (
        <Aviso key={d.campo} tipo="rojo">
          Discrepancia en <strong>{d.campo}</strong>: el anuncio (XML) dice {d.valor_xml} y el pliego {d.valor_pliego}.
        </Aviso>
      ))}

      <dl className="grid grid-cols-2 gap-4 rounded-xl border border-slate-200 bg-white p-5 text-sm shadow-sm md:grid-cols-4 dark:border-slate-800 dark:bg-slate-900">
        <div>
          <dt className="text-xs uppercase tracking-wide text-slate-500">Publicada</dt>
          <dd className="font-medium">
            {fechaCorta(f.fecha_publicacion)}
            {f.fecha_fuente === "aproximada" && <span className="ml-1 text-xs text-amber-700">(aprox.)</span>}
          </dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wide text-slate-500">Importe sin IVA (XML)</dt>
          <dd className="font-medium tabular-nums">
            {euros(f.importe_sin_iva)}
            {f.por_lote && <span className="ml-1 text-xs text-slate-500">entra por lote {f.lotes_incluidos?.join(", ")}</span>}
          </dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wide text-slate-500">Cierre (XML)</dt>
          <dd className="font-medium tabular-nums">{fechaHora(f.fin_plazo_xml)}</dd>
        </div>
        <div>
          <dt className="text-xs uppercase tracking-wide text-slate-500">Tipo · CPV</dt>
          <dd className="font-medium">
            {TIPOS_CONTRATO[f.tipo_contrato ?? ""] ?? f.tipo_contrato ?? "—"}
            <span className="block text-xs font-normal text-slate-500">{(f.cpv ?? []).join(", ")}</span>
          </dd>
        </div>
      </dl>

      {e ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Seccion titulo="1. Qué piden">
            <p>{e.que_piden.resumen}</p>
            <dl>
              <Dato etiqueta="Objeto" campo={e.que_piden.objeto} />
            </dl>
          </Seccion>

          <Seccion titulo="2. Cuánto pagan">
            <dl className="grid gap-3 sm:grid-cols-2">
              <DatoImporte etiqueta="Presupuesto sin IVA" importe={e.cuanto_pagan.importe_sin_iva} xml={f.importe_sin_iva} />
              <DatoImporte etiqueta="Presupuesto con IVA" importe={e.cuanto_pagan.importe_con_iva} xml={f.importe_con_iva} />
              <DatoImporte etiqueta="Valor estimado" importe={e.cuanto_pagan.valor_estimado} xml={f.valor_estimado} />
              <Dato etiqueta="Duración" campo={e.cuanto_pagan.duracion} />
              <Dato etiqueta="Prórrogas" campo={e.cuanto_pagan.prorrogas} />
              <Dato etiqueta="Forma de pago" campo={e.cuanto_pagan.forma_pago} />
            </dl>
          </Seccion>

          <Seccion titulo="3. Cómo se puntúa">
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr className="text-left text-xs uppercase tracking-wide text-slate-500">
                    <th className="py-1 pr-3">Criterio</th>
                    <th className="py-1 pr-3">Puntos</th>
                    <th className="py-1">Cómo se calcula</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {e.baremo.criterios.map((c, i) => (
                    <tr key={i} className="align-top">
                      <td className="py-2 pr-3">
                        {c.criterio}
                        {c.lote && <span className="text-xs text-slate-500"> (lote {c.lote})</span>}
                        <span className="block text-xs text-slate-500">{c.tipo === "automatico" ? "Automático" : "Juicio de valor"}</span>
                      </td>
                      <td className="py-2 pr-3 tabular-nums">{c.puntos ?? "—"}</td>
                      <td className="py-2">
                        {c.como_se_calcula === "No verificado" ? (
                          <span className="rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-900">No verificado</span>
                        ) : (
                          c.como_se_calcula
                        )}
                        {c.documento && (
                          <span className="block text-xs text-slate-500">
                            {c.documento}
                            {c.pagina ? `, pág. ${c.pagina}` : ""}
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-xs text-slate-500">Total: {e.baremo.total_puntos ?? "—"} puntos</p>
            <dl className="space-y-3">
              <Dato etiqueta="Fórmula del precio (literal)" campo={e.baremo.formula_precio} literal />
              <Dato etiqueta="Baja anormal o temeraria (literal)" campo={e.baremo.baja_temeraria} literal />
            </dl>
          </Seccion>

          <Seccion titulo="4. Cuándo cierra">
            <dl className="space-y-3">
              <Dato etiqueta="Fecha y hora" campo={e.cierre.fecha_hora} respaldo={f.fin_plazo_xml ? fechaHora(f.fin_plazo_xml) : null} />
              <Dato etiqueta="Dónde presentar" campo={e.cierre.donde_presentar} respaldo={f.donde_presentar_xml} />
            </dl>
            {e.observaciones && <p className="text-xs text-slate-500">Observaciones: {e.observaciones}</p>}
          </Seccion>
        </div>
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

      <Seccion titulo="Por qué está en la lista">
        <ul className="list-disc pl-5 text-slate-600 dark:text-slate-300">
          {(f.motivo_inclusion ?? []).map((m, i) => (
            <li key={i}>{m}</li>
          ))}
        </ul>
        {(f.no_verificado ?? []).length > 0 && (
          <p className="text-amber-800 dark:text-amber-300">
            Campos no verificados (la cita no se encontró en el pliego): {f.no_verificado?.join(", ")}
          </p>
        )}
      </Seccion>
    </article>
  );
}
