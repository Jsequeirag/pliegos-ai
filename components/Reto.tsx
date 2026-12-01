import { IconoAlerta, IconoCheck } from "@/components/Iconos";
import { Insignia, Panel } from "@/components/Ui";
import type { ResultadoDia } from "@/lib/types";

function Requisito({ ok, titulo, detalle }: { ok: boolean | "parcial"; titulo: string; detalle: string }) {
  const estado =
    ok === true
      ? { tono: "exito" as const, texto: "Cumplido", Icono: IconoCheck, circulo: "bg-exito-suave text-exito" }
      : ok === "parcial"
        ? { tono: "aviso" as const, texto: "Parcial", Icono: IconoAlerta, circulo: "bg-aviso-suave text-aviso" }
        : { tono: "peligro" as const, texto: "Pendiente", Icono: IconoAlerta, circulo: "bg-peligro-suave text-peligro" };
  const Icono = estado.Icono;
  return (
    <li className="flex gap-3 py-3.5 first:pt-0 last:pb-0">
      <span className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full ${estado.circulo}`}>
        <Icono tamano={14} />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          <p className="text-sm font-medium">{titulo}</p>
          <Insignia tono={estado.tono}>{estado.texto}</Insignia>
        </div>
        <p className="mt-0.5 text-sm leading-relaxed text-tenue">{detalle}</p>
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
    <Panel className="grid lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
      <div className="border-b border-borde bg-superficie-2 p-5 lg:rounded-l-lg lg:border-b-0 lg:border-r sm:p-6">
        <h2 className="text-base font-semibold">Requisitos del reto</h2>
        <p className="mt-3 text-sm leading-relaxed text-texto-2">
          Saca todas las licitaciones publicadas el 24 de noviembre de 2026 en España relacionadas con desarrollo web,
          software e inteligencia artificial, con un importe inferior a 70.000 €. Para cada licitación: datos básicos
          (expediente, órgano, título y enlace directo) y 4 bloques sacados de los pliegos (PCAP/PPT): qué piden, cuánto
          pagan, baremo y cierre.
        </p>
      </div>
      <div className="p-5 sm:p-6">
        {r ? (
          <ul className="divide-y divide-borde">
            <Requisito
              ok
              titulo="Todas las del 24/11, España, web/software/IA, < 70.000 €"
              detalle={`${ti.length} licitaciones tras revisar ${r.candidatas.toLocaleString("es-ES")} candidatas de PLACSP y las plataformas autonómicas; ${resultado?.descartes.length ?? 0} descartes revisables con su motivo.`}
            />
            <Requisito
              ok
              titulo="Datos básicos y enlace directo"
              detalle="Expediente, órgano de contratación, título y enlace a la ficha oficial en cada fila y cada ficha."
            />
            <Requisito
              ok={todasLeidas ? true : "parcial"}
              titulo="Qué piden · Cuánto pagan · Baremo · Cierre, del pliego"
              detalle={`Pliegos leídos en ${leidas.length} de ${ti.length}. Cada dato lleva su cita literal y página; ${r.campos_no_verificados} citas sin verificar.`}
            />
            <Requisito
              ok
              titulo="Fórmula del precio y baja temeraria literales"
              detalle="Se copian tal cual del pliego (un validador comprueba que el texto está en la página citada); si el pliego la tiene en imagen o la remite a un anexo, se indica."
            />
          </ul>
        ) : (
          <p className="text-sm text-tenue">Resultados pendientes de ejecución.</p>
        )}
      </div>
    </Panel>
  );
}
