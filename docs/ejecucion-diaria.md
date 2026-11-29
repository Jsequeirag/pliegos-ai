# Ejecución diaria

PLACSP bloquea las IPs de la nube, así que el pipeline se ejecuta en una máquina local (o en un runner de GitHub
Actions instalado en ella). Sin `--fecha`, procesa **ayer en hora de Madrid**. Es idempotente: repetir no duplica filas
ni vuelve a pagar descargas o llamadas a la IA.

## Comando

```bash
.venv\Scripts\python.exe pipeline.py            # ayer (Europe/Madrid): ingest → filtrar → docs → extraer → informe → web
.venv\Scripts\python.exe pipeline.py --sin-ia   # igual, sin llamar a Claude (usa la caché si existe)
```

Requisitos: `.env` con `OPENROUTER_API_KEY` (o `ANTHROPIC_API_KEY` si `llm.proveedor: anthropic`; si no, las dudosas se incluyen y los pliegos quedan sin leer) y, para OCR de
pliegos escaneados, Tesseract con el idioma `spa`. El código de salida es 1 si algún paso registró errores (quedan en la
tabla `runs` y en el log), aunque el resto del lote se haya procesado.

Tras el pipeline, publicar en la web:

```bash
git add public/data && git commit -m "Resultados del $(date +%F)" && git push
```

El push a `main` con cambios en `public/**` lanza `.github/workflows/pages.yml` y la web se actualiza sola.

## Windows: Programador de tareas

1. Crear `scripts\diario.ps1`:

   ```powershell
   Set-Location F:\Cursos\RAG\pliegos-ai
   .venv\Scripts\python.exe pipeline.py *>> logs\diario.log
   git add public/data
   git commit -m "Resultados diarios $(Get-Date -Format yyyy-MM-dd)"
   git push
   ```

2. Programador de tareas → Crear tarea básica → Diariamente a las 07:00 → Acción "Iniciar un programa":
   `powershell.exe -NoProfile -ExecutionPolicy Bypass -File F:\Cursos\RAG\pliegos-ai\scripts\diario.ps1`.
3. Marcar "Ejecutar tanto si el usuario inició sesión como si no" para que el push use las credenciales guardadas (GCM).

## Linux / macOS: cron

```cron
0 7 * * * cd ~/pliegos-ai && .venv/bin/python pipeline.py >> logs/cron.log 2>&1 && git add public/data && git commit -m "Resultados diarios" && git push
```

## GitHub Actions con runner propio

`.github/workflows/diario.yml` se ejecuta a las 06:00 UTC en un runner `self-hosted` (la máquina local) y termina con
`git commit && git push` de `public/data/`. Para activarlo:

1. GitHub → *Settings → Actions → Runners → New self-hosted runner* y seguir las instrucciones en la máquina local.
2. Crear el secreto `OPENROUTER_API_KEY` en *Settings → Secrets and variables → Actions*.
3. Dejar el runner como servicio. El workflow también se puede lanzar a mano (*Run workflow*) con una fecha concreta.
