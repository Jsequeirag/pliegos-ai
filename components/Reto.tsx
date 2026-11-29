import type { ResultadoDia } from "@/lib/types";

function Fila({ ok, titulo, detalle }: { ok: boolean | "parcial"; titulo: string; detalle: string }) {
  const icono = ok === true ? "✓" : ok === "parcial" ? "◐" : "✗";
  const color =
    ok === true
      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300"
      : ok === "parcial"
        ? "bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300"
        : "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300";
  return (
    <li className="flex gap-3">
      <span className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-sm font-bold ${color}`}>
        {icono}
      </span>
      <div>
        <p className="font-medium">{titulo}</p>
        <p className="text-sm text-slate-600 dark:text-slate-300">{detalle}</p>
      </div>
    </li>
  );
}

/** El enunciado del reto y cómo se cumple cada punto con los resultados publicados. */
export default function Reto({ resultado }: { resultado: ResultadoDia | null }) {
  const r = resultado?.resumen;
  const fichas = resultado?.licitaciones ?? [];
  const ti = fichas.filter((f) => !f.excluida_por_pliego);
  const leidas = ti.filter((f) => f.extraccion);
  const todasLeidas = ti.length > 0 && leidas.length === ti.length;

  return (
    <section className="rounded-xl border border-sky-200 bg-sky-50/60 p-5 dark:border-sky-900 dark:bg-sky-950/40">
      <h2 className="text-lg font-semibold">El reto</h2>
      <blockquote className="mt-2 border-l-4 border-sky-300 pl-4 text-sm italic text-slate-700 dark:border-sky-700 dark:text-slate-300">
        Saca todas las licitaciones publicadas el 24 de noviembre de 2026 en España relacionadas con desarrollo web,
        software e inteligencia artificial, con un importe inferior a 70.000 €. Para cada licitación: datos básicos
        (expediente, órgano, título y enlace directo) y 4 bloques sacados de los pliegos (PCAP/PPT): qué piden, cuánto
        pagan, baremo y cierre.
      </blockquote>
      {r ? (
        <ul className="mt-4 grid gap-3 md:grid-cols-2">
          <Fila
            ok
            titulo="Todas las del 24/11, España, web/software/IA, < 70.000 €"
            detalle={`${ti.length} licitaciones tras revisar ${r.candidatas.toLocaleString("es-ES")} candidatas de PLACSP y las plataformas autonómicas; ${resultado?.descartes.length ?? 0} descartes revisables con su motivo.`}
          />
          <Fila
            ok
            titulo="Datos básicos y enlace directo"
            detalle="Expediente, órgano de contratación, título y enlace a la ficha oficial en cada fila y cada ficha."
          />
          <Fila
            ok={todasLeidas ? true : "parcial"}
            titulo="Qué piden · Cuánto pagan · Baremo · Cierre, del pliego"
            detalle={`Pliegos leídos en ${leidas.length} de ${ti.length}. Cada dato lleva su cita literal y página; ${r.campos_no_verificados} citas sin verificar.`}
          />
          <Fila
            ok
            titulo="Fórmula del precio y baja temeraria literales"
            detalle="Se copian tal cual del pliego (un validador comprueba que el texto está en la página citada); si el pliego la tiene en imagen o la remite a un anexo, se indica."
          />
        </ul>
      ) : (
        <p className="mt-3 text-sm text-slate-600">Resultados pendientes de ejecución.</p>
      )}
    </section>
  );
}
