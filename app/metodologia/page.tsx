import type { ReactNode } from "react";
import { CabeceraPagina, Panel } from "@/components/Ui";
import { leerIndice, leerResultado, REPO_URL } from "@/lib/data";

function Paso({ numero, titulo, ultimo = false, children }: { numero: number; titulo: string; ultimo?: boolean; children: ReactNode }) {
  return (
    <li className="relative flex gap-4 pb-8 last:pb-0">
      {!ultimo && <span aria-hidden className="absolute left-4 top-9 h-[calc(100%-2.25rem)] w-px bg-borde" />}
      <span className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-primario/30 bg-primario-suave text-sm font-semibold text-primario-texto">
        {numero}
      </span>
      <div className="min-w-0 pt-1">
        <h2 className="font-semibold">{titulo}</h2>
        <div className="mt-1 max-w-3xl text-sm leading-relaxed text-texto-2">{children}</div>
      </div>
    </li>
  );
}

export default function Metodologia() {
  const ultima = leerIndice()[0];
  const supuestos = ultima ? leerResultado(ultima.fecha)?.supuestos : undefined;

  return (
    <div className="space-y-8">
      <CabeceraPagina
        titulo="Metodología"
        descripcion={
          <p>
            Seis pasos, siempre en el mismo orden: primero reglas sobre los datos oficiales, la IA solo donde hace falta y
            un validador que comprueba cada cita.
          </p>
        }
      />

      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Panel className="p-6">
          <ol>
            <Paso numero={1} titulo="Fuentes">
              Solo datos abiertos oficiales: los feeds ATOM/CODICE de la Plataforma de Contratación del Sector Público
              (sindicación 643) y de las plataformas autonómicas agregadas (1044). Los contratos menores (1143) solo se
              cuentan. Para fechas pasadas se usa el ZIP mensual más el feed vivo.
            </Paso>
            <Paso numero={2} titulo="Filtro por reglas">
              Orden fijo: fecha del anuncio de licitación (DOC_CN, hora de Madrid) → anuladas → importe sin IVA &lt;
              70.000 € (o algún lote de la temática que cumpla) → temática (CPV 72/48 o palabras clave en castellano, catalán, euskera
              y gallego). Las rectificaciones y los anuncios previos del día no cuentan como publicación.
            </Paso>
            <Paso numero={3} titulo="Casos dudosos">
              Si hay palabra clave de la temática sin CPV 72/48 (o CPV de hardware), Claude Haiku decide con un motivo. Ante la duda se
              incluye. Los descartes con alguna señal de la temática quedan publicados para revisión.
            </Paso>
            <Paso numero={4} titulo="Lectura de pliegos">
              Se descargan PCAP, PPT y anexos de criterios; se extrae el texto por página (OCR si hace falta) y Claude
              Sonnet devuelve los 4 bloques en un formato fijo. Cada dato lleva una cita literal y su página.
            </Paso>
            <Paso numero={5} titulo="Verificación">
              Un validador determinista busca cada cita en la página indicada y sus vecinas (coincidencia exacta o
              aproximada ≥ 90). Si no aparece, el dato se marca <strong className="font-medium text-aviso">No verificado</strong>.
              La fórmula de precio y la baja temeraria deben ser literales. Los importes y la fecha de cierre se contrastan
              con el XML.
            </Paso>
            <Paso numero={6} titulo="Reproducible" ultimo>
              Un solo comando por fecha; caché en cada etapa, de modo que repetir no duplica filas ni vuelve a pagar
              descargas o llamadas a la IA. Código y resultados en{" "}
              <a href={REPO_URL} className="font-medium text-primario-texto hover:underline">
                GitHub
              </a>
              .
            </Paso>
          </ol>
        </Panel>

        {supuestos && (
          <Panel className="self-start">
            <h2 className="border-b border-borde px-5 py-3.5 font-semibold">Supuestos de la última ejecución</h2>
            <dl className="divide-y divide-borde">
              {Object.entries(supuestos).map(([clave, texto]) => (
                <div key={clave} className="flex gap-3 px-5 py-3">
                  <dt className="w-8 shrink-0 font-mono text-xs font-medium text-primario-texto">{clave}</dt>
                  <dd className="text-sm leading-relaxed text-texto-2">{texto}</dd>
                </div>
              ))}
            </dl>
          </Panel>
        )}
      </div>
    </div>
  );
}
