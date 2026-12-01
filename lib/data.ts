// Lectura de public/data/ en tiempo de build (Server Components). No hay servidor en producción.
import { readFileSync, existsSync } from "node:fs";
import path from "node:path";
import type { EntradaIndice, FichaResultado, ResultadoDia } from "./types";

// PLIEGOS_DATOS_DIR solo para builds de prueba con el fixture de ejemplo (nunca en public/data/).
const DATOS_PRUEBA = process.env.PLIEGOS_DATOS_DIR;
const DATOS = DATOS_PRUEBA ? path.resolve(DATOS_PRUEBA) : path.join(process.cwd(), "public", "data");
export const PENDIENTE = "pendiente";
export const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
export const REPO_URL = process.env.NEXT_PUBLIC_REPO_URL ?? "https://github.com/Jsequeirag/pliegos-ai";

export function leerIndice(): EntradaIndice[] {
  const ruta = path.join(DATOS, "index.json");
  if (!existsSync(ruta)) return [];
  const entradas = JSON.parse(readFileSync(ruta, "utf-8")) as EntradaIndice[];
  return DATOS_PRUEBA ? entradas : entradas.filter((e) => !e.es_ejemplo);
}

export function leerResultado(fecha: string): ResultadoDia | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(fecha)) return null;
  const ruta = path.join(DATOS, fecha, "resultado.json");
  if (!existsSync(ruta)) return null;
  return JSON.parse(readFileSync(ruta, "utf-8")) as ResultadoDia;
}

export function hayExcel(fecha: string): boolean {
  return existsSync(path.join(DATOS, fecha, "resultado.xlsx"));
}

/** Parámetros de /[fecha]; con datos vacíos, un único "pendiente" (la exportación estática exige al menos uno). */
export function fechasParaRutas(): { fecha: string }[] {
  const fechas = leerIndice().map((e) => ({ fecha: e.fecha }));
  return fechas.length > 0 ? fechas : [{ fecha: PENDIENTE }];
}

export function slug(ficha: FichaResultado): string {
  const limpio = ficha.expediente
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^A-Za-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .toLowerCase()
    .slice(0, 60);
  return `${ficha.id}-${limpio || "licitacion"}`;
}

export function conBase(ruta: string): string {
  return `${BASE_PATH}${ruta}`;
}

const euro = new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" });

export function euros(valor: number | null | undefined): string {
  return valor === null || valor === undefined ? "—" : euro.format(valor);
}

export function fechaLarga(iso: string): string {
  const [a, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(a, m - 1, d)).toLocaleDateString("es-ES", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** Fecha larga con solo la primera letra en mayúscula: «Martes, 24 de noviembre de 2026». */
export function fechaTitulo(iso: string): string {
  const texto = fechaLarga(iso);
  return texto.charAt(0).toUpperCase() + texto.slice(1);
}

export function fechaCorta(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [a, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${a}`;
}

export function fechaHora(iso: string | null | undefined): string {
  if (!iso) return "—";
  const fecha = fechaCorta(iso);
  const hora = iso.length > 10 ? iso.slice(11, 16) : "";
  return hora ? `${fecha} ${hora}` : fecha;
}

export const TIPOS_CONTRATO: Record<string, string> = {
  "1": "Suministros",
  "2": "Servicios",
  "3": "Obras",
  "7": "Administrativo especial",
  "8": "Privado",
  "21": "Gestión de servicios públicos",
  "22": "Concesión de servicios",
  "31": "Concesión de obras",
  "40": "Colaboración público-privada",
  "50": "Patrimonial",
};
