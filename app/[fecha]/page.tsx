import ResultadosDia from "@/components/ResultadosDia";
import { Aviso, Migas } from "@/components/Ui";
import { fechaCorta, fechasParaRutas, leerResultado } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return fechasParaRutas();
}

export default async function PaginaFecha(props: PageProps<"/[fecha]">) {
  const { fecha } = await props.params;
  const resultado = leerResultado(fecha);

  return (
    <div className="space-y-6">
      <Migas items={[{ texto: "Resultados", href: "/" }, { texto: fechaCorta(fecha) }]} />
      {resultado ? (
        <ResultadosDia resultado={resultado} />
      ) : (
        <Aviso>
          <p className="font-medium">Resultados pendientes de ejecución.</p>
        </Aviso>
      )}
    </div>
  );
}
