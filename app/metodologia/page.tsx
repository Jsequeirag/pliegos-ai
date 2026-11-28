import { Seccion } from "@/components/Ui";
import { leerIndice, leerResultado, REPO_URL } from "@/lib/data";

export default function Metodologia() {
  const ultima = leerIndice()[0];
  const supuestos = ultima ? leerResultado(ultima.fecha)?.supuestos : undefined;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold tracking-tight">Metodología</h1>
      <div className="grid gap-4 lg:grid-cols-2">
        <Seccion titulo="1. Fuentes">
          <p>
            Solo datos abiertos oficiales: los feeds ATOM/CODICE de la Plataforma de Contratación del Sector Público
            (sindicación 643) y de las plataformas autonómicas agregadas (1044). Los contratos menores (1143) solo se
            cuentan. Para fechas pasadas se usa el ZIP mensual más el feed vivo.
          </p>
        </Seccion>
        <Seccion titulo="2. Filtro por reglas">
          <p>
            Orden fijo: fecha del anuncio de licitación (DOC_CN, hora de Madrid) → anuladas → importe sin IVA &lt; 70.000 €
            (o algún lote TI que cumpla) → temática (CPV 72/48 o palabras clave en castellano, catalán, euskera y gallego).
            Las rectificaciones y los anuncios previos del día no cuentan como publicación.
          </p>
        </Seccion>
        <Seccion titulo="3. Casos dudosos">
          <p>
            Si hay palabra clave TI sin CPV TI (o CPV de hardware), Claude Haiku decide con un motivo. Ante la duda se
            incluye. Los descartes con señal TI quedan publicados para revisión.
          </p>
        </Seccion>
        <Seccion titulo="4. Lectura de pliegos">
          <p>
            Se descargan PCAP, PPT y anexos de criterios; se extrae el texto por página (OCR si hace falta) y Claude Sonnet
            devuelve los 4 bloques en un formato fijo. Cada dato lleva una cita literal y su página.
          </p>
        </Seccion>
        <Seccion titulo="5. Verificación">
          <p>
            Un validador determinista busca cada cita en la página indicada y sus vecinas (coincidencia exacta o
            aproximada ≥ 90). Si no aparece, el dato se marca <strong>No verificado</strong>. La fórmula de precio y la baja
            temeraria deben ser literales. Los importes y la fecha de cierre se contrastan con el XML.
          </p>
        </Seccion>
        <Seccion titulo="6. Reproducible">
          <p>
            Un solo comando por fecha; caché en cada etapa, de modo que repetir no duplica filas ni vuelve a pagar
            descargas o llamadas a la IA. Código y resultados en{" "}
            <a href={REPO_URL} className="text-sky-700 hover:underline">
              GitHub
            </a>
            .
          </p>
        </Seccion>
      </div>
      {supuestos && (
        <Seccion titulo="Supuestos aplicados en la última ejecución">
          <dl className="grid gap-2 sm:grid-cols-2">
            {Object.entries(supuestos).map(([clave, texto]) => (
              <div key={clave}>
                <dt className="text-xs font-semibold text-slate-500">{clave}</dt>
                <dd>{texto}</dd>
              </div>
            ))}
          </dl>
        </Seccion>
      )}
    </div>
  );
}
