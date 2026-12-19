# SkyBrief

Copiloto de briefing de despacho: reúne NOTAMs y clima de un aeropuerto, los decodifica con reglas
y entrega un briefing en español con semáforo de riesgo (el resumen con LLM llega el Día 4).

> Proyecto de portafolio en construcción (Día 3 de 5). Costo: $0 — todo con herramientas
> gratuitas y un LLM local (Ollama).

## Estado

- [x] Día 1: entorno + primera búsqueda de NOTAMs con Playwright (FAA NOTAM Search)
- [x] Día 2: scraper robusto (reintentos, scroll infinito, texto ICAO completo, trazas de Playwright), METAR/TAF (aviationweather.gov), fixtures offline
- [x] Día 3: decodificador por reglas (código Q), semáforo de riesgo, briefing en español, CLI y modo offline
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
.\.venv\Scripts\python.exe -m skybrief MSLP --weather          # briefing en español con semáforo
.\.venv\Scripts\python.exe -m skybrief KJFK -v                 # también lista los NOTAMs verdes
.\.venv\Scripts\python.exe -m skybrief KJFK --json             # briefing completo en JSON
.\.venv\Scripts\python.exe -m skybrief KJFK --window 6         # solo lo relevante en las próximas 6 h
.\.venv\Scripts\python.exe -m skybrief MSLP --raw --icao       # listado simple del Día 2 + mensaje ICAO
.\.venv\Scripts\python.exe -m skybrief KJFK --trace-dir traces # traza de Playwright si falla
```

**Demo sin red ni Chrome** (usa los fixtures; la hora se fija porque los NOTAMs vencen):

```powershell
.\.venv\Scripts\python.exe -m skybrief KJFK --fixtures tests\fixtures --weather --now 2026-12-19T14:00Z
```

### Cómo se decide el semáforo

| Nivel | Cuándo |
|-------|--------|
| ROJO | Aeródromo o pista cerrados (código Q `FA`/`MR` + condición de cierre, o "RWY xx CLSD" explícito en el texto); clima LIFR, viento/ráfaga >= 35 kt, funnel cloud o ceniza |
| ÁMBAR | Procedimiento, ayuda o iluminación fuera de servicio; calle de rodaje cerrada; peligros (obras, aves, nieve); actividad en el espacio aéreo; cambios en pista/procedimientos; clima IFR, tormenta, viento >= 25 kt, METAR de más de 2 h |
| VERDE | Informativos, cancelaciones, restablecimientos, obstáculos iluminados |

Cada NOTAM muestra su **motivo** y **cómo se decodificó** (qué código Q o palabra clave). Un NOTAM
de texto libre sin regla **no se da por seguro**: aparece en "REQUIEREN LECTURA" y se cuenta aparte
(el Día 4 los pasará al LLM). Los umbrales de clima son didácticos, no operativos.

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
- Por lo anterior, los tests no cubren la interacción con el sitio real, solo el parseo y las reglas.
- Las tablas del código Q (`skybrief/qcode.py`) se escribieron de la clasificación ICAO Doc 8126 y deben
  contrastarse con la fuente antes de un uso real; un código ausente se reporta como desconocido.
- El semáforo no evalúa la línea D (horario): un NOTAM con horario diario cuenta como vigente todo su
  rango y el horario se muestra para que lo lea una persona.
- El mensaje ICAO de FNS puede traer la línea E corrupta (ej. `CLSDTWY ARSTRCTN>0? TO|` en KJFK 02/434);
  por eso se muestra el texto tradicional de FNS y se decodifica con ambos.
- Un cierre de pista parcial ("RWY 13/31 CLSD EXC ...") sigue en ROJO, con aviso de posible cierre parcial:
  ante la duda no se baja el riesgo. En aeropuertos grandes el ÁMBAR casi nunca está vacío (JFK: ~100 NOTAMs
  de luces y letreros), así que el ROJO y el orden por prioridad operativa son lo informativo.
- Muchos aeropuertos no emiten TAF; `--weather` lo informa como aviso, no como error.

## Uso de IA

Ver [AI_USAGE.md](AI_USAGE.md).
