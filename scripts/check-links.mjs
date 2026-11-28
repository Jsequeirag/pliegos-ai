// Comprueba que todos los enlaces internos (href/src) de out/ apuntan a un archivo existente (SC-06).
// Uso: npm run check  (tras npm run build). Respeta NEXT_PUBLIC_BASE_PATH.
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

const OUT = path.resolve("out");
const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";

function archivosHtml(dir) {
  return readdirSync(dir).flatMap((nombre) => {
    const ruta = path.join(dir, nombre);
    if (statSync(ruta).isDirectory()) return archivosHtml(ruta);
    return nombre.endsWith(".html") ? [ruta] : [];
  });
}

function destino(href) {
  let ruta = decodeURIComponent(href.split("#")[0].split("?")[0]);
  if (BASE && ruta.startsWith(BASE)) ruta = ruta.slice(BASE.length) || "/";
  const local = path.join(OUT, ruta);
  if (ruta.endsWith("/")) return path.join(local, "index.html");
  return local;
}

if (!existsSync(OUT)) {
  console.error("No existe out/: ejecuta antes `npm run build`.");
  process.exit(2);
}

const rotos = [];
let revisados = 0;
for (const archivo of archivosHtml(OUT)) {
  const html = readFileSync(archivo, "utf-8");
  for (const [, href] of html.matchAll(/(?:href|src)="([^"]+)"/g)) {
    if (!href.startsWith("/") || href.startsWith("//")) continue; // externos y anclas: fuera de alcance
    revisados += 1;
    const local = destino(href);
    if (!existsSync(local) && !existsSync(`${local}.html`)) {
      rotos.push(`${path.relative(OUT, archivo)} → ${href}`);
    }
  }
}

console.log(`Enlaces internos revisados: ${revisados}`);
if (rotos.length > 0) {
  console.error(`Enlaces rotos (${rotos.length}):\n  ${[...new Set(rotos)].join("\n  ")}`);
  process.exit(1);
}
console.log("Sin enlaces rotos.");
