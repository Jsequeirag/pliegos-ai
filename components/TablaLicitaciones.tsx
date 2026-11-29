"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
} from "@tanstack/react-table";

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

const euro = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" });
const columna = createColumnHelper<FilaTabla>();

function cierreLegible(iso: string | null): string {
  if (!iso) return "—";
  const [a, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${a}${iso.length > 10 ? ` ${iso.slice(11, 16)}` : ""}`;
}

export default function TablaLicitaciones({ filas, fecha }: { filas: FilaTabla[]; fecha: string }) {
  const [busqueda, setBusqueda] = useState("");
  const [orden, setOrden] = useState<SortingState>([{ id: "importe", desc: false }]);

  const columnas = useMemo(
    () => [
      columna.accessor("expediente", {
        header: "Expediente",
        cell: (c) => (
          <Link href={`/${fecha}/${c.row.original.slug}/`} className="font-medium text-sky-700 hover:underline dark:text-sky-400">
            {c.getValue()}
          </Link>
        ),
      }),
      columna.accessor("titulo", {
        header: "Objeto",
        cell: (c) => <span className="line-clamp-3">{c.getValue()}</span>,
      }),
      columna.accessor("organo", { header: "Órgano", cell: (c) => <span className="line-clamp-2">{c.getValue()}</span> }),
      // Sin importe → undefined, para que `sortUndefined: "last"` lo deje al final (null se ordenaría como 0 €)
      columna.accessor((fila) => fila.importe ?? undefined, {
        id: "importe",
        header: "Importe sin IVA",
        cell: (c) => (
          <span className="whitespace-nowrap tabular-nums">
            {c.getValue() === undefined ? "—" : euro.format(c.getValue() as number)}
            {c.row.original.porLote && <span className="ml-1 text-xs text-slate-500">(por lote)</span>}
          </span>
        ),
        sortUndefined: "last",
      }),
      columna.accessor("cierre", {
        header: "Cierre",
        cell: (c) => <span className="whitespace-nowrap tabular-nums">{cierreLegible(c.getValue())}</span>,
      }),
      columna.accessor("pliegos", {
        header: "Pliegos",
        cell: (c) => {
          const v = c.getValue();
          const estilos = {
            leidos: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300",
            pendientes: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300",
            excluida: "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-300",
          } as const;
          const texto = { leidos: "Leídos", pendientes: "Pendientes", excluida: "No es TI" } as const;
          return (
            <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${estilos[v]}`}>
              {texto[v]}
              {c.row.original.avisos > 0 && ` · ${c.row.original.avisos} ⚠`}
            </span>
          );
        },
      }),
    ],
    [fecha],
  );

  // TanStack Table no es compatible con la memoización del React Compiler; el componente funciona igual.
  // eslint-disable-next-line react-hooks/incompatible-library
  const tabla = useReactTable({
    data: filas,
    columns: columnas,
    state: { globalFilter: busqueda, sorting: orden },
    onGlobalFilterChange: setBusqueda,
    onSortingChange: setOrden,
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getSortedRowModel: getSortedRowModel(),
    globalFilterFn: "includesString",
  });

  return (
    <div className="space-y-3">
      <label className="block">
        <span className="sr-only">Buscar</span>
        <input
          type="search"
          value={busqueda}
          onChange={(e) => setBusqueda(e.target.value)}
          placeholder="Buscar por expediente, objeto u órgano…"
          className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm focus:border-sky-500 focus:outline-none focus:ring-2 focus:ring-sky-200 dark:border-slate-700 dark:bg-slate-900 dark:focus:ring-sky-900"
        />
      </label>
      <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
        <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
          <thead className="bg-slate-50 dark:bg-slate-900">
            {tabla.getHeaderGroups().map((grupo) => (
              <tr key={grupo.id}>
                {grupo.headers.map((cabecera) => {
                  const sentido = cabecera.column.getIsSorted();
                  return (
                    <th key={cabecera.id} scope="col" className="px-3 py-2 text-left font-semibold text-slate-700 dark:text-slate-200">
                      <button
                        type="button"
                        onClick={cabecera.column.getToggleSortingHandler()}
                        className="inline-flex items-center gap-1 hover:text-sky-700"
                      >
                        {flexRender(cabecera.column.columnDef.header, cabecera.getContext())}
                        <span aria-hidden className="text-xs text-slate-400">
                          {sentido === "asc" ? "▲" : sentido === "desc" ? "▼" : "↕"}
                        </span>
                      </button>
                    </th>
                  );
                })}
              </tr>
            ))}
          </thead>
          <tbody className="divide-y divide-slate-100 bg-white dark:divide-slate-800 dark:bg-slate-950">
            {tabla.getRowModel().rows.map((fila) => (
              <tr key={fila.id} className="align-top hover:bg-slate-50 dark:hover:bg-slate-900">
                {fila.getVisibleCells().map((celda) => (
                  <td key={celda.id} className="px-3 py-2">
                    {flexRender(celda.column.columnDef.cell, celda.getContext())}
                  </td>
                ))}
              </tr>
            ))}
            {tabla.getRowModel().rows.length === 0 && (
              <tr>
                <td colSpan={columnas.length} className="px-3 py-6 text-center text-slate-500">
                  Ninguna licitación coincide con la búsqueda.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-slate-500">
        {tabla.getRowModel().rows.length} de {filas.length} licitaciones · pulsa una cabecera para ordenar
      </p>
    </div>
  );
}
