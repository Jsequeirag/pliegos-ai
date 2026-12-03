import type { Metadata } from "next";
import Link from "next/link";
import { IBM_Plex_Mono, IBM_Plex_Sans } from "next/font/google";
import { BotonGitHub } from "@/components/GitHub";
import Navegacion from "@/components/Navegacion";
import "./globals.css";

const texto = IBM_Plex_Sans({ variable: "--font-texto", subsets: ["latin"], weight: ["400", "500", "600", "700"] });
const codigo = IBM_Plex_Mono({ variable: "--font-codigo", subsets: ["latin"], weight: ["400", "500"] });

export const metadata: Metadata = {
  title: "Pliegos AI · Licitaciones de desarrollo web, software e inteligencia artificial",
  description:
    "Licitaciones públicas españolas de desarrollo web, software e IA por debajo de 70.000 € sin IVA, con los pliegos leídos y citados.",
};

function Logotipo() {
  return (
    <Link href="/" className="flex items-center gap-2.5">
      <span
        aria-hidden
        className="flex h-8 w-8 items-center justify-center rounded-md bg-primario text-[13px] font-bold tracking-tight text-white dark:text-fondo"
      >
        P
      </span>
      <span className="leading-tight">
        <span className="block whitespace-nowrap text-[15px] font-semibold">Pliegos AI</span>
        <span className="hidden text-xs text-tenue sm:block">Desarrollo web, software e inteligencia artificial</span>
      </span>
    </Link>
  );
}

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="es" className={`${texto.variable} ${codigo.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        <a
          href="#contenido"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-superficie focus:px-3 focus:py-2"
        >
          Saltar al contenido
        </a>
        <header className="sticky top-0 z-40 border-b border-borde bg-superficie/90 backdrop-blur supports-[backdrop-filter]:bg-superficie/80">
          <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
            <Logotipo />
            <div className="flex items-center gap-2">
              <Navegacion />
              <span aria-hidden className="mx-1 hidden h-5 w-px bg-borde sm:block" />
              <span className="hidden sm:block">
                <BotonGitHub />
              </span>
            </div>
          </div>
        </header>

        <main id="contenido" className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6 sm:py-10">
          {children}
        </main>

        <footer className="border-t border-borde bg-superficie">
          <div className="mx-auto flex max-w-7xl flex-col gap-1 px-4 py-6 text-xs text-tenue sm:flex-row sm:justify-between sm:px-6">
            <p>Fuente: datos abiertos de la Plataforma de Contratación del Sector Público (sindicación 643 y 1044).</p>
            <p>Cada dato de los pliegos lleva su cita literal y página.</p>
          </div>
        </footer>
      </body>
    </html>
  );
}
