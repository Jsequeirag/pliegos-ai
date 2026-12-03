"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
} from "@tanstack/react-table";
import { IconoAlerta, IconoBuscar, IconoChevron, IconoOrden } from "@/components/Iconos";

export interface FilaTabla {
  slug: string;
  expediente: string;
  titulo: string;
  organo: string;
  importe: number | null;
  cierre: string | null;
  pliegos: "leidos" | "pendientes" | "excluida";
  avisos: number;
  porLote: boolean;
}

type Filtro = "todas" | FilaTabla["pliegos"];

const euro = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" });
const columna = createColumnHelper<FilaTabla>();

const ESTADOS = {
  leidos: { texto: "Pliegos leídos", clase: "bg-exito-suave text-exito ring-exito/20" },
  pendientes: { texto: "Pendiente", clase: "bg-superficie-2 text-tenue ring-borde-fuerte" },
  excluida: { texto: "Fuera de temática", clase: "bg-peligro-suave text-peligro ring-peligro/20" },
} as const;

const FILTROS: { id: Filtro; texto: string }[] = [
  { id: "leidos", texto: "Leídas" },
  { id: "pendientes", texto: "Pendientes" },
  { id: "excluida", texto: "Fuera de temática" },
  { id: "todas", texto: "Todas" },
];

/** Minúsculas y sin tildes, para buscar «informatica» y encontrar «informática». */
function normalizar(texto: string): string {
  return texto
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase();
}

function partesCierre(iso: string | null): { fecha: string; hora: string } | null {
  if (!iso) return null;
  const [a, m, d] = iso.slice(0, 10).split("-");
  return { fecha: `${d}/${m}/${a}`, hora: iso.length > 10 ? iso.slice(11, 16) : "" };
}

export default function TablaLicitaciones({ filas, fecha }: { filas: FilaTabla[]; fecha: string }) {
  const router = useRouter();
  const [busqueda, setBusqueda] = useState("");
  const [filtro, setFiltro] = useState<Filtro>(() => (filas.some((f) => f.pliegos === "leidos") ? "leidos" : "todas"));
  const [orden, setOrden] = useState<SortingState>([{ id: "importe", desc: false }]);

  const conteos = useMemo(() => {
    const c: Record<Filtro, number> = { todas: filas.length, leidos: 0, pendientes: 0, excluida: 0 };
    for (const f of filas) c[f.pliegos] += 1;
    return c;
  }, [filas]);

  const visibles = useMemo(() => {
    const q = normalizar(busqueda.trim());
    return filas.filter(
      (f) =>
        (filtro === "todas" || f.pliegos === filtro) &&
        (!q || normalizar(`${f.expediente} ${f.titulo} ${f.organo}`).includes(q)),
    );
  }, [filas, busqueda, filtro]);

  const columnas = useMemo(
    () => [
      columna.accessor("titulo", {
        header: "Licitación",
        cell: (c) => {
          const f = c.row.original;
          return (
            <div className="min-w-[18rem] max-w-xl">
              <Link
                href={`/${fecha}/${f.slug}/`}
                onClick={(e) => e.stopPropagation()}
                className="line-clamp-2 font-medium text-texto hover:text-primario-texto hover:underline"
              >
                {f.titulo}
              </Link>
              <p className="mt-1 flex flex-wrap items-center gap-x-2 text-xs text-tenue">
                <span className="font-mono text-texto-2">{f.expediente}</span>
                <span aria-hidden>·</span>
                <span className="line-clamp-1">{f.organo}</span>
              </p>
            </div>
          );
        },
      }),
      // Sin importe → undefined, para que `sortUndefined: "last"` lo deje al final (null se ordenaría como 0 €)
      columna.accessor((fila) => fila.importe ?? undefined, {
        id: "importe",
        header: "Importe sin IVA",
        meta: { derecha: true },
        cell: (c) => (
          <div className="whitespace-nowrap text-right tabular-nums">
            <span className="font-medium">
              {c.getValue() === undefined ? "—" : euro.format(c.getValue() as number)}
            </span>
            {c.row.original.porLote && <span className="block text-xs text-tenue">por lote</span>}
          </div>
        ),
        sortUndefined: "last",
      }),
      columna.accessor("cierre", {
        header: "Fin de plazo",
        cell: (c) => {
          const p = partesCierre(c.getValue());
          return p ? (
            <div className="whitespace-nowrap tabular-nums">
              <span>{p.fecha}</span>
              {p.hora && <span className="block text-xs text-tenue">{p.hora} h</span>}
            </div>
          ) : (
            <span className="text-tenue">—</span>
          );
        },
      }),
      columna.accessor("pliegos", {
        header: "Estado",
        cell: (c) => {
          const e = ESTADOS[c.getValue()];
          const avisos = c.row.original.avisos;
          return (
            <div className="flex flex-col items-start gap-1">
              <span
                className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${e.clase}`}
              >
                {e.texto}
              </span>
              {avisos > 0 && (
                <span className="inline-flex items-center gap-1 whitespace-nowrap text-xs text-aviso">
                  <IconoAlerta tamano={12} />
                  {avisos} {avisos === 1 ? "aviso" : "avisos"}
                </span>
              )}
            </div>
          );
        },
      }),
      columna.display({
        id: "abrir",
        header: () => <span className="sr-only">Abrir</span>,
        cell: () => <IconoChevron className="text-borde-fuerte transition-colors group-hover:text-tenue" />,
      }),
    ],
    [fecha],
  );

  // TanStack Table no es compatible con la memoización del React Compiler; el componente funciona igual.
  // eslint-disable-next-line react-hooks/incompatible-library
  const tabla = useReactTable({
    data: visibles,
    columns: columnas,
    state: { sorting: orden },
    onSortingChange: setOrden,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <div className="overflow-hidden rounded-lg border border-borde bg-superficie shadow-xs">
      <div className="flex flex-col gap-3 border-b border-borde p-3 sm:flex-row sm:items-center sm:justify-between">
        <label className="relative block sm:w-80">
          <span className="sr-only">Buscar licitaciones</span>
          <IconoBuscar className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-tenue" />
          <input
            type="search"
            value={busqueda}
            onChange={(e) => setBusqueda(e.target.value)}
            placeholder="Buscar por expediente, objeto u órgano"
            className="h-9 w-full rounded-md border border-borde-fuerte bg-superficie pl-9 pr-3 text-sm placeholder:text-tenue focus:border-primario focus:outline-none focus:ring-2 focus:ring-primario/20"
          />
        </label>
        <div role="group" aria-label="Filtrar por estado" className="flex flex-wrap gap-1 rounded-md bg-superficie-2 p-1">
          {FILTROS.filter((f) => f.id === "todas" || conteos[f.id] > 0).map((f) => {
            const activo = filtro === f.id;
            return (
              <button
                key={f.id}
                type="button"
                aria-pressed={activo}
                onClick={() => setFiltro(f.id)}
                className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-sm font-medium transition-colors ${
                  activo ? "bg-superficie text-texto shadow-xs ring-1 ring-borde" : "text-tenue hover:text-texto"
                }`}
              >
                {f.texto}
                <span className={`text-xs tabular-nums ${activo ? "text-primario-texto" : "text-tenue"}`}>
                  {conteos[f.id]}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Móvil: tarjetas en lugar de tabla, con selector de orden. */}
      <div className="md:hidden">
        <label className="flex items-center justify-between gap-3 border-b border-borde bg-superficie-2 px-3 py-2 text-xs text-tenue">
          Ordenar por
          <select
            value={`${orden[0]?.id ?? "importe"}:${orden[0]?.desc ? "desc" : "asc"}`}
            onChange={(e) => {
              const [id, sentido] = e.target.value.split(":");
              setOrden([{ id, desc: sentido === "desc" }]);
            }}
            className="h-8 rounded-md border border-borde-fuerte bg-superficie px-2 text-sm text-texto"
          >
            <option value="importe:asc">Importe (menor primero)</option>
            <option value="importe:desc">Importe (mayor primero)</option>
            <option value="cierre:asc">Fin de plazo (más próximo)</option>
            <option value="titulo:asc">Objeto (A–Z)</option>
          </select>
        </label>
        <ul className="divide-y divide-borde">
          {tabla.getRowModel().rows.map((fila) => {
            const f = fila.original;
            const e = ESTADOS[f.pliegos];
            const cierre = partesCierre(f.cierre);
            return (
              <li key={fila.id}>
                <Link href={`/${fecha}/${f.slug}/`} className="block px-4 py-3.5 active:bg-superficie-2">
                  <p className="line-clamp-3 text-sm font-medium">{f.titulo}</p>
                  <p className="mt-1 line-clamp-1 text-xs text-tenue">
                    <span className="font-mono text-texto-2">{f.expediente}</span> · {f.organo}
                  </p>
                  <div className="mt-2.5 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-sm">
                    <span className="font-semibold tabular-nums">
                      {f.importe === null ? "—" : euro.format(f.importe)}
                      {f.porLote && <span className="ml-1 text-xs font-normal text-tenue">por lote</span>}
                    </span>
                    {cierre && (
                      <span className="text-xs text-tenue tabular-nums">
                        Cierra {cierre.fecha}
                        {cierre.hora && ` ${cierre.hora} h`}
                      </span>
                    )}
                    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${e.clase}`}>
                      {e.texto}
                    </span>
                    {f.avisos > 0 && (
                      <span className="inline-flex items-center gap-1 text-xs text-aviso">
                        <IconoAlerta tamano={12} />
                        {f.avisos} {f.avisos === 1 ? "aviso" : "avisos"}
                      </span>
                    )}
                  </div>
                </Link>
              </li>
            );
          })}
        </ul>
      </div>

      <div className="hidden overflow-x-auto md:block">
        <table className="min-w-full text-sm">
          <thead className="bg-superficie-2">
            {tabla.getHeaderGroups().map((grupo) => (
              <tr key={grupo.id} className="border-b border-borde">
                {grupo.headers.map((cabecera) => {
                  const ordenable = cabecera.column.getCanSort();
                  const sentido = cabecera.column.getIsSorted();
                  const derecha = (cabecera.column.columnDef.meta as { derecha?: boolean } | undefined)?.derecha;
                  return (
                    <th
                      key={cabecera.id}
                      scope="col"
                      aria-sort={sentido === "asc" ? "ascending" : sentido === "desc" ? "descending" : undefined}
                      className={`px-4 py-2.5 text-xs font-medium text-tenue ${derecha ? "text-right" : "text-left"}`}
                    >
                      {ordenable ? (
                        <button
                          type="button"
                          onClick={cabecera.column.getToggleSortingHandler()}
                          className={`inline-flex items-center gap-1 hover:text-texto ${sentido ? "text-texto" : ""}`}
                        >
                          {flexRender(cabecera.column.columnDef.header, cabecera.getContext())}
                          <IconoOrden sentido={sentido} tamano={13} />
                        </button>
                      ) : (
                        flexRender(cabecera.column.columnDef.header, cabecera.getContext())
                      )}
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-borde">
            {tabla.getRowModel().rows.map((fila) => (
              <tr
                key={fila.id}
                onClick={() => router.push(`/${fecha}/${fila.original.slug}/`)}
                className="group cursor-pointer align-top transition-colors hover:bg-superficie-2"
              >
                {fila.getVisibleCells().map((celda) => (
                  <td key={celda.id} className="px-4 py-3.5">
                    {flexRender(celda.column.columnDef.cell, celda.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {tabla.getRowModel().rows.length === 0 && (
        <div className="px-4 py-12 text-center text-sm">
          <p className="font-medium">Ninguna licitación coincide con la búsqueda.</p>
          <button
            type="button"
            onClick={() => {
              setBusqueda("");
              setFiltro("todas");
            }}
            className="mt-2 text-primario-texto hover:underline"
          >
            Quitar filtros
          </button>
        </div>
      )}

      <p className="border-t border-borde bg-superficie-2 px-4 py-2.5 text-xs text-tenue">
        Mostrando {tabla.getRowModel().rows.length} de {filas.length} licitaciones · ordena pulsando una cabecera
      </p>
    </div>
  );
}
