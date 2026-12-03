import Link from "next/link";
import type { ReactNode } from "react";
import type { Campo, Importe } from "@/lib/types";
import { euros } from "@/lib/data";
import { IconoAlerta, IconoChevron, IconoDocumento, IconoInfo } from "@/components/Iconos";

/* ---------- Botones ---------- */

const BOTON_BASE =
  "inline-flex items-center justify-center gap-2 rounded-md text-sm font-medium transition-colors disabled:opacity-50";

export const boton = {
  primario: `${BOTON_BASE} h-9 px-4 bg-primario text-white hover:bg-primario-hover dark:text-fondo`,
  secundario: `${BOTON_BASE} h-9 px-4 border border-borde-fuerte bg-superficie text-texto hover:bg-superficie-2`,
  fantasma: `${BOTON_BASE} h-9 px-3 text-texto-2 hover:bg-superficie-2 hover:text-texto`,
} as const;

/* ---------- Insignias de estado ---------- */

export type Tono = "exito" | "aviso" | "peligro" | "neutro" | "primario";

const TONOS: Record<Tono, string> = {
  exito: "bg-exito-suave text-exito ring-exito/20",
  aviso: "bg-aviso-suave text-aviso ring-aviso/25",
  peligro: "bg-peligro-suave text-peligro ring-peligro/20",
  neutro: "bg-superficie-2 text-tenue ring-borde-fuerte",
  primario: "bg-primario-suave text-primario-texto ring-primario/20",
};

export function Insignia({ tono = "neutro", children }: { tono?: Tono; children: ReactNode }) {
  return (
    <span
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${TONOS[tono]}`}
    >
      {children}
    </span>
  );
}

/* ---------- Contenedores ---------- */

export function Panel({ children, className = "" }: { children: ReactNode; className?: string }) {
  return <div className={`rounded-lg border border-borde bg-superficie shadow-xs ${className}`}>{children}</div>;
}

/** Indicador numérico (KPI). */
export function Tarjeta({ titulo, valor, detalle }: { titulo: string; valor: ReactNode; detalle?: string }) {
  return (
    <Panel className="p-4">
      <p className="text-sm text-tenue">{titulo}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums tracking-tight">{valor}</p>
      {detalle && <p className="mt-0.5 text-xs text-tenue">{detalle}</p>}
    </Panel>
  );
}

export function Aviso({ tipo = "info", children }: { tipo?: "info" | "ambar" | "rojo"; children: ReactNode }) {
  const estilos = {
    info: { caja: "border-primario/20 bg-primario-suave", icono: "text-primario-texto", Icono: IconoInfo },
    ambar: { caja: "border-aviso/25 bg-aviso-suave", icono: "text-aviso", Icono: IconoAlerta },
    rojo: { caja: "border-peligro/25 bg-peligro-suave", icono: "text-peligro", Icono: IconoAlerta },
  }[tipo];
  const Icono = estilos.Icono;
  return (
    <div role="status" className={`flex gap-3 rounded-lg border px-4 py-3 text-sm text-texto ${estilos.caja}`}>
      <Icono className={`mt-0.5 shrink-0 ${estilos.icono}`} />
      <div className="min-w-0">{children}</div>
    </div>
  );
}

/** Bloque de contenido con cabecera; `numero` muestra el paso (1–4) y `id` permite enlazarlo. */
export function Seccion({
  titulo,
  numero,
  id,
  children,
}: {
  titulo: string;
  numero?: number;
  id?: string;
  children: ReactNode;
}) {
  return (
    <section id={id}>
      <Panel>
        <header className="flex items-center gap-3 border-b border-borde px-5 py-3.5">
          {numero !== undefined && (
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-primario-suave text-xs font-semibold text-primario-texto">
              {numero}
            </span>
          )}
          <h2 className="text-base font-semibold">{titulo}</h2>
        </header>
        <div className="space-y-5 px-5 py-5 text-sm leading-relaxed">{children}</div>
      </Panel>
    </section>
  );
}

/** Ruta de navegación; el último elemento es la página actual. */
export function Migas({ items }: { items: { texto: string; href?: string }[] }) {
  return (
    <nav aria-label="Ruta" className="text-sm">
      <ol className="flex flex-wrap items-center gap-1.5 text-tenue">
        {items.map((m, i) => (
          <li key={i} className="flex items-center gap-1.5">
            {i > 0 && <IconoChevron tamano={14} className="text-borde-fuerte" />}
            {m.href ? (
              <Link href={m.href} className="hover:text-texto hover:underline">
                {m.texto}
              </Link>
            ) : (
              <span aria-current="page" className="max-w-[40ch] truncate font-medium text-texto">
                {m.texto}
              </span>
            )}
          </li>
        ))}
      </ol>
    </nav>
  );
}

export function CabeceraPagina({
  migas,
  titulo,
  descripcion,
  acciones,
}: {
  migas?: { texto: string; href?: string }[];
  titulo: ReactNode;
  descripcion?: ReactNode;
  acciones?: ReactNode;
}) {
  return (
    <div className="space-y-4">
      {migas && <Migas items={migas} />}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0 max-w-3xl space-y-1.5">
          <h1 className="text-2xl font-semibold tracking-tight sm:text-[1.75rem]">{titulo}</h1>
          {descripcion && <div className="text-[15px] leading-relaxed text-texto-2">{descripcion}</div>}
        </div>
        {acciones && <div className="flex flex-wrap gap-2">{acciones}</div>}
      </div>
    </div>
  );
}

/* ---------- Datos extraídos de los pliegos ---------- */

const NO_VERIFICADO = "No verificado";

export function SelloNoVerificado() {
  return (
    <Insignia tono="aviso">
      <IconoAlerta tamano={12} /> No verificado
    </Insignia>
  );
}

function Etiqueta({ children }: { children: ReactNode }) {
  return <dt className="mb-1 text-xs font-medium text-tenue">{children}</dt>;
}

/** Valor con su cita literal y página; "No verificado" en ámbar. */
export function Dato({
  etiqueta,
  campo,
  literal = false,
  respaldo,
  anuncio,
  vacio = "No consta en los pliegos leídos",
}: {
  etiqueta: string;
  campo: Campo;
  literal?: boolean;
  respaldo?: string | null; // dato del anuncio (XML) si el pliego no lo da
  anuncio?: string | null; // dato exacto del anuncio que se muestra antes que el del pliego
  vacio?: string; // texto si no hay dato
}) {
  const noVerificado = campo.valor === NO_VERIFICADO;
  return (
    <div>
      <Etiqueta>{etiqueta}</Etiqueta>
      <dd>
        {anuncio && (
          <span className="mb-1 block text-texto">
            {anuncio} <span className="text-xs text-tenue">(según el anuncio oficial)</span>
          </span>
        )}
        {campo.valor === null && respaldo ? (
          <span>
            {respaldo}{" "}
            <span className="text-xs text-tenue">(según el anuncio oficial; el pliego no lo indica)</span>
          </span>
        ) : campo.valor === null ? (
          <span className="text-tenue">{vacio}</span>
        ) : noVerificado ? (
          <SelloNoVerificado />
        ) : literal ? (
          <pre className="whitespace-pre-wrap break-words rounded-md border border-borde bg-superficie-2 px-3 py-2.5 font-mono text-[12.5px] leading-relaxed text-texto">
            {campo.valor}
          </pre>
        ) : (
          <span className="text-texto">{campo.valor}</span>
        )}
        <Cita cita={campo.cita} documento={campo.documento} pagina={campo.pagina} />
      </dd>
    </div>
  );
}

export function DatoImporte({ etiqueta, importe, xml }: { etiqueta: string; importe: Importe; xml?: number | null }) {
  return (
    <div>
      <Etiqueta>{etiqueta}</Etiqueta>
      <dd className="tabular-nums">
        {importe.valor === null ? (
          importe.cita ? (
            <SelloNoVerificado />
          ) : (
            <span className="text-tenue">No consta{xml != null ? ` (XML: ${euros(xml)})` : ""}</span>
          )
        ) : (
          <span className="text-lg font-semibold">{euros(importe.valor)}</span>
        )}
        <Cita cita={importe.cita} documento={importe.documento} pagina={importe.pagina} />
      </dd>
    </div>
  );
}

/** Fuente del dato: documento y página, con el texto literal del pliego. */
export function Cita({ cita, documento, pagina }: { cita: string | null; documento: string | null; pagina: number | null }) {
  if (!cita) return null;
  return (
    <figure className="mt-2 border-l-2 border-borde-fuerte pl-3">
      <blockquote className="text-xs leading-relaxed text-tenue">«{cita}»</blockquote>
      {documento && (
        <figcaption className="mt-1 inline-flex items-center gap-1 text-[11px] font-medium text-texto-2">
          <IconoDocumento tamano={12} />
          {documento}
          {pagina ? `, pág. ${pagina}` : ""}
        </figcaption>
      )}
    </figure>
  );
}
