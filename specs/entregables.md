# Entregables del formulario de Impulsax

Fecha límite: **viernes 5 de diciembre de 2026, 23:59 (hora peninsular)**.
Formulario: https://impulsax.es/trabaja-con-nosotros/fde-licitaciones/?origen=linkedin

## 1. Enlace a resultados: web Next.js en GitHub Pages
**Enlace que se pega en el formulario**: `https://<usuario>.github.io/pliegos-ai/`.
Es una app Next.js exportada en estático, con portada (cifras y supuestos), tabla de licitaciones con búsqueda, una ficha por licitación
con los 4 bloques y sus citas, descartes, metodología y botones a **GitHub**, **Excel** y **JSON**.
Desde la web se llega al repo, y desde el README del repo se llega a la web.

Alternativa: conectar el repo a Vercel (raíz por defecto) y pegar la URL `*.vercel.app`.

Cómo se llena (los datos reales solo pueden generarse en tu máquina, porque PLACSP bloquea IPs de nube):
1. Pronto (T049): publica la web vacía con el aviso "Resultados pendientes de ejecución" para tener ya la URL.
2. En tu máquina: `python pipeline.py --fecha 2026-11-24` (genera `output/` y copia los datos a `public/data/`).
3. Revisa en local: `npm run dev` → http://localhost:3000.
4. `git add output public/data && git commit -m "Resultados 2026-11-24" && git push`.
5. GitHub Actions compila la app Next.js y la publica; en 2-3 minutos la URL pública muestra los resultados. Ábrela en modo incógnito y en el móvil para comprobarla.

### El repo (enlazado desde la web)
Repo público `pliegos-ai` con:
- `README.md`: qué hace, cómo ejecutarlo, supuestos (copiar tabla S1–S11), resultados y limitaciones.
- `output/licitaciones_2026-11-24.xlsx`, `output/informe_2026-11-24.md`, `output/resultado_2026-11-24.json`.
- `specs/` (demuestra el método SDD) y `CLAUDE.md`.
- `docs/validacion-2026-11-24.md`: cómo se contrastó con PLACSP y diferencias encontradas.
- `docs/conversacion-ia.md`: conversación exportada.
- Nada de `.env` ni `data/` (PDFs pesados).

- La app Next.js en la raíz (`app/`, `lib/`) con sus datos en `public/data/`, y `.github/workflows/pages.yml`, que la compila y publica.

El README empieza con el enlace a la web de resultados.

## 2. Vídeo de 2-4 minutos (guion orientativo)
| Tiempo | Qué mostrar |
|---|---|
| 0:00-0:20 | Problema y resultado: "N licitaciones TI < 70k del 24/11, con los 4 bloques sacados del pliego". |
| 0:20-0:50 | Método: spec → plan → tareas → Claude Code. Enseñar `spec.md` (supuestos) y `tasks.md`. |
| 0:50-1:40 | Ejecución: `python pipeline.py --fecha 2026-11-24` (acelerado), contadores por etapa. |
| 1:40-2:40 | Resultado en la **web pública**: portada, búsqueda en la tabla, una ficha con citas y página, un "No verificado", botón a GitHub y descarga del Excel. |
| 2:40-3:30 | Cómo se usaría a diario, plataformas autonómicas y camino a SaaS (respuesta de abajo). |
| 3:30-4:00 | Limitaciones honestas y siguiente paso. |

Herramientas: OBS o Loom. Subir como "no listado" en YouTube o Loom y pegar el enlace.

## 3. Conversación con la IA
- En Claude Code: `/export` → guardar como `docs/conversacion-ia.md` (y adjuntar si el formulario pide archivo).
- Incluir también esta conversación de especificación si se puede exportar.

## 4. Respuesta abierta (100+ caracteres) — borrador
> Lo ejecutaría a diario de forma desatendida en una máquina propia (PLACSP bloquea IPs de nube) con cron o un
> runner self-hosted de GitHub Actions a las 7:00: procesa el día anterior, es idempotente y solo paga IA por lo nuevo.
> Las plataformas autonómicas ya entran vía el feed oficial de "plataformas agregadas" de PLACSP (Catalunya, Euskadi,
> Madrid, Andalucía, Galicia, Navarra…); como algunas publican con retraso o sin pliegos enlazados, añadiría
> conectores directos a sus perfiles y una reconciliación diaria por expediente para detectar huecos. Para el SaaS
> interno, separaría las etapas en workers con cola (Redis), pasaría de SQLite a Postgres, expondría una API FastAPI
> y un panel donde el equipo marque "me presento / descarto", con perfil de empresa (CPV, importes, solvencia) para
> puntuar el encaje y alertas por email/Slack. Cada dato de pliego seguiría llevando cita y página para que nadie
> tenga que fiarse a ciegas de la IA.

Ajustar con datos reales tras la ejecución (nº de licitaciones, coste por día, tiempo).
