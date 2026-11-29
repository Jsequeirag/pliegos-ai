import type { ReactNode } from "react";
import type { Campo, Importe } from "@/lib/types";
import { euros } from "@/lib/data";

export function Tarjeta({ titulo, valor, detalle }: { titulo: string; valor: ReactNode; detalle?: string }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{titulo}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{valor}</p>
      {detalle && <p className="mt-1 text-xs text-slate-500">{detalle}</p>}
    </div>
  );
}

export function Aviso({ tipo = "info", children }: { tipo?: "info" | "ambar" | "rojo"; children: ReactNode }) {
  const estilos = {
    info: "border-sky-200 bg-sky-50 text-sky-900 dark:border-sky-900 dark:bg-sky-950 dark:text-sky-200",
    ambar: "border-amber-300 bg-amber-50 text-amber-900 dark:border-amber-800 dark:bg-amber-950 dark:text-amber-200",
    rojo: "border-rose-300 bg-rose-50 text-rose-900 dark:border-rose-800 dark:bg-rose-950 dark:text-rose-200",
  } as const;
  return <div className={`rounded-lg border px-4 py-3 text-sm ${estilos[tipo]}`}>{children}</div>;
}

export function Seccion({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <h2 className="mb-3 text-lg font-semibold">{titulo}</h2>
      <div className="space-y-3 text-sm leading-relaxed">{children}</div>
    </section>
  );
}

const NO_VERIFICADO = "No verificado";

/** Valor con su cita literal y página; "No verificado" en ámbar. */
export function Dato({
  etiqueta,
  campo,
  literal = false,
  respaldo,
}: {
  etiqueta: string;
  campo: Campo;
  literal?: boolean;
  respaldo?: string | null; // dato del anuncio (XML) si el pliego no lo da
}) {
  const noVerificado = campo.valor === NO_VERIFICADO;
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{etiqueta}</dt>
      <dd className="mt-0.5">
        {campo.valor === null && respaldo ? (
          <span>
            {respaldo} <span className="text-xs text-slate-500">(según el anuncio oficial; el pliego no lo indica)</span>
          </span>
        ) : campo.valor === null ? (
          <span className="text-slate-400">No consta en los pliegos leídos</span>
        ) : noVerificado ? (
          <span className="rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-900 dark:bg-amber-900/40 dark:text-amber-200">
            No verificado
          </span>
        ) : literal ? (
          <blockquote className="border-l-4 border-sky-300 bg-slate-50 px-3 py-2 font-mono text-[13px] dark:border-sky-700 dark:bg-slate-950">
            {campo.valor}
          </blockquote>
        ) : (
          <span>{campo.valor}</span>
        )}
        <Cita cita={campo.cita} documento={campo.documento} pagina={campo.pagina} />
      </dd>
    </div>
  );
}

export function DatoImporte({ etiqueta, importe, xml }: { etiqueta: string; importe: Importe; xml?: number | null }) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{etiqueta}</dt>
      <dd className="mt-0.5 tabular-nums">
        {importe.valor === null ? (
          importe.cita ? (
            <span className="rounded bg-amber-100 px-1.5 py-0.5 font-medium text-amber-900 dark:bg-amber-900/40 dark:text-amber-200">
              No verificado
            </span>
          ) : (
            <span className="text-slate-400">No consta{xml != null ? ` (XML: ${euros(xml)})` : ""}</span>
          )
        ) : (
          <span className="font-medium">{euros(importe.valor)}</span>
        )}
        <Cita cita={importe.cita} documento={importe.documento} pagina={importe.pagina} />
      </dd>
    </div>
  );
}

export function Cita({ cita, documento, pagina }: { cita: string | null; documento: string | null; pagina: number | null }) {
  if (!cita) return null;
  return (
    <p className="mt-1 text-xs text-slate-500">
      «{cita}»{documento && <span className="ml-1 font-medium">— {documento}{pagina ? `, pág. ${pagina}` : ""}</span>}
    </p>
  );
}
