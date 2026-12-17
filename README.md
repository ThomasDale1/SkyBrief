# SkyBrief

Copiloto de briefing de despacho: reúne NOTAMs y clima de un aeropuerto y (próximamente)
genera un resumen en español con semáforo de riesgo.

> Proyecto de portafolio en construcción (Día 1 de 5). Costo: $0 — todo con herramientas
> gratuitas y un LLM local (Ollama).

## Estado

- [x] Día 1: entorno + primera búsqueda de NOTAMs con Playwright (FAA NOTAM Search)
- [ ] Día 2: scraper robusto (reintentos, paginación, texto ICAO completo, trazas de Playwright), METAR/TAF (aviationweather.gov), fixtures offline
- [ ] Día 3: decodificador por reglas + CLI
- [ ] Día 4: clasificación y resumen con LLM local (Ollama)
- [ ] Día 5: UI Streamlit, CI, v1.0

## Instalación (Windows)

Requiere Google Chrome instalado (Playwright lo usa con `channel="chrome"`, no descarga navegadores).

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Uso (Día 1)

```powershell
.\.venv\Scripts\python.exe -m skybrief MSLP
.\.venv\Scripts\python.exe -m skybrief MSLP --json
```

Playwright abre una ventana de Chrome (es normal, ver "Limitaciones") y se imprimen los NOTAMs vigentes.

## Limitaciones conocidas

- FNS (`notams.aim.faa.gov`) responde *Access Denied* al Chrome en modo headless, por eso el
  scraper corre con ventana visible. No se usan técnicas para evadir la protección del sitio.
- FNS es informativo; no sustituye una fuente oficial de briefing (14 CFR 91.103).
- Solo se lee la tabla de resultados (condición resumida); el texto ICAO completo llega el Día 2.

## Uso de IA

Ver [AI_USAGE.md](AI_USAGE.md).
