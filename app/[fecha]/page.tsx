import Link from "next/link";
import ResultadosDia from "@/components/ResultadosDia";
import { Aviso } from "@/components/Ui";
import { fechasParaRutas, leerResultado } from "@/lib/data";

export const dynamicParams = false;

export function generateStaticParams() {
  return fechasParaRutas();
}

export default async function PaginaFecha(props: PageProps<"/[fecha]">) {
  const { fecha } = await props.params;
  const resultado = leerResultado(fecha);

  return (
    <div className="space-y-4">
      <Link href="/" className="text-sm text-sky-700 hover:underline">
        ← Última fecha
      </Link>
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
