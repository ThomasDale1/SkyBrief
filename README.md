# SkyBrief

Copiloto de briefing de despacho: reúne NOTAMs y clima de un aeropuerto y (próximamente)
genera un resumen en español con semáforo de riesgo.

> Proyecto de portafolio en construcción (Día 2 de 5). Costo: $0 — todo con herramientas
> gratuitas y un LLM local (Ollama).

## Estado

- [x] Día 1: entorno + primera búsqueda de NOTAMs con Playwright (FAA NOTAM Search)
- [x] Día 2: scraper robusto (reintentos, scroll infinito, texto ICAO completo, trazas de Playwright), METAR/TAF (aviationweather.gov), fixtures offline
- [ ] Día 3: decodificador por reglas + CLI
- [ ] Día 4: clasificación y resumen con LLM local (Ollama)
- [ ] Día 5: UI Streamlit, CI, v1.0

## Instalación (Windows)

Requiere Google Chrome instalado (Playwright lo usa con `channel="chrome"`, no descarga navegadores).

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Uso

```powershell
.\.venv\Scripts\python.exe -m skybrief MSLP                    # NOTAMs
.\.venv\Scripts\python.exe -m skybrief MSLP --weather --icao   # + METAR/TAF + mensaje ICAO
.\.venv\Scripts\python.exe -m skybrief KJFK --json             # {"icao", "notams", "weather"?}
.\.venv\Scripts\python.exe -m skybrief KJFK --trace-dir traces # traza de Playwright si falla
```

Playwright abre una ventana de Chrome (es normal, ver "Limitaciones"). Si falla, reintenta con
espera creciente (3 intentos); una traza guardada se abre con
`.\.venv\Scripts\python.exe -m playwright show-trace traces\<archivo>.zip`.

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Corren sin red ni navegador, con respuestas reales guardadas en `tests/fixtures/`. Para
regenerar un fixture de FNS (necesita red y Chrome):
`python tools/capture_fixture.py KJFK tests/fixtures/fns_KJFK.json --limit 9`.

## Limitaciones conocidas

- FNS (`notams.aim.faa.gov`) responde *Access Denied* al Chrome en modo headless, por eso el
  scraper corre con ventana visible. No se usan técnicas para evadir la protección del sitio.
- FNS es informativo; no sustituye una fuente oficial de briefing (14 CFR 91.103).
- FNS carga 30 filas por vez (scroll infinito); el scraper desplaza hasta reunir el total del banner
  (KJFK: 155 NOTAMs en ~12 s) y falla si el conteo no coincide.
- El texto ICAO se lee del modelo de datos que la propia página usa (`globalScope.notams`); si un cambio
  del sitio lo oculta, se cae a leer la tabla (sin texto ICAO). Unos NOTAMs (p. ej. LTA) no traen ICAO.
- Por lo anterior, los tests no cubren la interacción con el sitio real, solo el parseo.
- Muchos aeropuertos no emiten TAF; `--weather` lo informa como aviso, no como error.

## Uso de IA

Ver [AI_USAGE.md](AI_USAGE.md).
