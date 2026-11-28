import type { Metadata } from "next";
import Link from "next/link";
import { Geist, Geist_Mono } from "next/font/google";
import { REPO_URL } from "@/lib/data";
import "./globals.css";

const geistSans = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });
const geistMono = Geist_Mono({ variable: "--font-geist-mono", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Licitaciones TI · PLACSP",
  description:
    "Licitaciones públicas españolas de desarrollo web, software e IA por debajo de 70.000 € sin IVA, con los pliegos leídos y citados.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="es" className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
        <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
          <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
            <Link href="/" className="text-base font-semibold tracking-tight">
              Licitaciones TI <span className="text-slate-400">· PLACSP</span>
            </Link>
            <nav className="flex items-center gap-4 text-sm">
              <Link href="/metodologia/" className="hover:text-sky-700">
                Metodología
              </Link>
              <a
                href={REPO_URL}
                className="rounded-lg bg-slate-900 px-3 py-1.5 font-medium text-white hover:bg-slate-700 dark:bg-slate-100 dark:text-slate-900"
              >
                Ver en GitHub
              </a>
            </nav>
          </div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">{children}</main>
        <footer className="border-t border-slate-200 py-6 text-center text-xs text-slate-500 dark:border-slate-800">
          Datos abiertos de la Plataforma de Contratación del Sector Público (sindicación 643 y 1044). Cada dato de los
          pliegos lleva su cita literal y página.
        </footer>
      </body>
    </html>
  );
}
