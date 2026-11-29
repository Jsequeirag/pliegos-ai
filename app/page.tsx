import Link from "next/link";
import { BotonGitHub } from "@/components/GitHub";
import { Aviso, Tarjeta } from "@/components/Ui";
import { fechaLarga, leerIndice, leerResultado } from "@/lib/data";

export default function Inicio() {
  const indice = leerIndice();
  const ultima = indice[0];
  const resultado = ultima ? leerResultado(ultima.fecha) : null;

  return (
    <div className="space-y-8">
      <section className="space-y-2">
        <h1 className="text-3xl font-bold tracking-tight">Licitaciones de desarrollo web, software e IA</h1>
        <p className="max-w-3xl text-slate-600 dark:text-slate-300">
          Cada día se revisan los anuncios de licitación publicados en la Plataforma de Contratación del Sector Público y
          en las plataformas autonómicas agregadas, se seleccionan los de TI por debajo de 70.000 € sin IVA y se leen sus
          pliegos: qué piden, cuánto pagan, cómo se puntúa y cuándo cierra.
        </p>
        <div className="pt-2">
          <BotonGitHub grande />
        </div>
      </section>

      {!ultima || !resultado ? (
        <Aviso>
          <p className="font-medium">Resultados pendientes de ejecución.</p>
          <p className="mt-1">Todavía no se ha publicado ninguna fecha. La web se actualiza al ejecutar el pipeline.</p>
        </Aviso>
      ) : (
        <>
          <section className="space-y-4">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-xl font-semibold capitalize">{fechaLarga(ultima.fecha)}</h2>
              <Link href={`/${ultima.fecha}/`} className="text-sm font-medium text-sky-700 hover:underline">
                Ver las {resultado.resumen.incluidas} licitaciones →
              </Link>
            </div>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Tarjeta titulo="Licitaciones TI" valor={resultado.resumen.incluidas} detalle="publicadas ese día" />
              <Tarjeta titulo="Pliegos leídos" valor={resultado.resumen.con_pliegos_leidos} />
              <Tarjeta titulo="Candidatas revisadas" valor={resultado.resumen.candidatas.toLocaleString("es-ES")} />
              <Tarjeta titulo="Descartes revisables" valor={resultado.resumen.descartes_relevantes} />
            </div>
          </section>

          {indice.length > 1 && (
            <section className="space-y-2">
              <h2 className="text-lg font-semibold">Fechas anteriores</h2>
              <ul className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
                {indice.slice(1).map((e) => (
                  <li key={e.fecha}>
                    <Link href={`/${e.fecha}/`} className="flex justify-between px-4 py-3 text-sm hover:bg-slate-50 dark:hover:bg-slate-800">
                      <span className="capitalize">{fechaLarga(e.fecha)}</span>
                      <span className="text-slate-500">{e.incluidas} licitaciones</span>
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}
    </div>
  );
}
