"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const ENLACES = [
  { href: "/", texto: "Resultados", activo: (p: string) => p !== "/metodologia" && !p.startsWith("/metodologia/") },
  { href: "/metodologia/", texto: "Metodología", activo: (p: string) => p.startsWith("/metodologia") },
];

/** Navegación principal con la sección activa marcada. */
export default function Navegacion() {
  const ruta = usePathname() ?? "/";
  return (
    <nav aria-label="Principal" className="flex items-center gap-1 text-sm">
      {ENLACES.map((e) => {
        const activo = e.activo(ruta);
        return (
          <Link
            key={e.href}
            href={e.href}
            aria-current={activo ? "page" : undefined}
            className={`rounded-md px-3 py-1.5 font-medium transition-colors ${
              activo ? "bg-primario-suave text-primario-texto" : "text-texto-2 hover:bg-superficie-2 hover:text-texto"
            }`}
          >
            {e.texto}
          </Link>
        );
      })}
    </nav>
  );
}
