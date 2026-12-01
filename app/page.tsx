import Link from "next/link";
import { BotonGitHub } from "@/components/GitHub";
import { IconoChevron } from "@/components/Iconos";
import Reto from "@/components/Reto";
import ResultadosDia from "@/components/ResultadosDia";
import { Aviso, Panel, boton } from "@/components/Ui";
import { fechaTitulo, leerIndice, leerResultado } from "@/lib/data";

export default function Inicio() {
  const indice = leerIndice();
  const ultima = indice[0];
  const resultado = ultima ? leerResultado(ultima.fecha) : null;

  return (
    <div className="space-y-10">
      <section className="flex flex-wrap items-end justify-between gap-6">
        <div className="max-w-3xl space-y-3">
          <p className="text-sm font-medium text-primario-texto">Contratación pública · España</p>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">
            Licitaciones de desarrollo web, software e inteligencia artificial
          </h1>
          <p className="text-base leading-relaxed text-texto-2">
            Anuncios de licitación de la Plataforma de Contratación del Sector Público y de las plataformas autonómicas,
            de TI y por debajo de 70.000 € sin IVA, con sus pliegos leídos: qué piden, cuánto pagan, cómo se puntúa y
            cuándo cierra.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link href="/metodologia/" className={boton.fantasma}>
            Cómo funciona
          </Link>
          <BotonGitHub grande />
        </div>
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
        <section className="space-y-3">
          <h2 className="text-lg font-semibold">Fechas anteriores</h2>
          <Panel>
            <ul className="divide-y divide-borde">
              {indice.slice(1).map((e) => (
                <li key={e.fecha}>
                  <Link
                    href={`/${e.fecha}/`}
                    className="flex items-center justify-between gap-4 px-4 py-3 text-sm transition-colors hover:bg-superficie-2"
                  >
                    <span className="font-medium">{fechaTitulo(e.fecha)}</span>
                    <span className="flex items-center gap-2 text-tenue">
                      {e.incluidas} licitaciones <IconoChevron tamano={14} />
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          </Panel>
        </section>
      )}
    </div>
  );
}
