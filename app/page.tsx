import Link from "next/link";
import { BotonGitHub } from "@/components/GitHub";
import Reto from "@/components/Reto";
import ResultadosDia from "@/components/ResultadosDia";
import { Aviso } from "@/components/Ui";
import { fechaLarga, leerIndice, leerResultado } from "@/lib/data";

export default function Inicio() {
  const indice = leerIndice();
  const ultima = indice[0];
  const resultado = ultima ? leerResultado(ultima.fecha) : null;

  return (
    <div className="space-y-8">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl space-y-2">
          <h1 className="text-3xl font-bold tracking-tight">Licitaciones de desarrollo web, software e IA</h1>
          <p className="text-slate-600 dark:text-slate-300">
            Anuncios de licitación de la Plataforma de Contratación del Sector Público y de las plataformas autonómicas,
            de TI y por debajo de 70.000 € sin IVA, con sus pliegos leídos: qué piden, cuánto pagan, cómo se puntúa y
            cuándo cierra.
          </p>
        </div>
        <BotonGitHub grande />
      </section>

      <Reto resultado={resultado} />

      {resultado ? (
        <ResultadosDia resultado={resultado} />
      ) : (
        <Aviso>
          <p className="font-medium">Resultados pendientes de ejecución.</p>
          <p className="mt-1">Todavía no se ha publicado ninguna fecha. La web se actualiza al ejecutar el pipeline.</p>
        </Aviso>
      )}

      {indice.length > 1 && (
        <section className="space-y-2">
          <h2 className="text-lg font-semibold">Fechas anteriores</h2>
          <ul className="divide-y divide-slate-200 rounded-xl border border-slate-200 bg-white dark:divide-slate-800 dark:border-slate-800 dark:bg-slate-900">
            {indice.slice(1).map((e) => (
              <li key={e.fecha}>
                <Link
                  href={`/${e.fecha}/`}
                  className="flex justify-between px-4 py-3 text-sm hover:bg-slate-50 dark:hover:bg-slate-800"
                >
                  <span className="capitalize">{fechaLarga(e.fecha)}</span>
                  <span className="text-slate-500">{e.incluidas} licitaciones</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
