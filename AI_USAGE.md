# Uso de IA en este proyecto

Declaración transparente de cómo se usó IA durante el desarrollo.

| Fecha | Herramienta | Para qué | Revisión humana |
|-------|-------------|----------|-----------------|
| 2026-12-17 | Claude Code (Claude Sonnet 5.5) | Estructura inicial, scraper de FAA NOTAM Search (primero Selenium, migrado a Playwright el mismo día), pruebas | Pendiente: el autor debe leer, ejecutar y poder explicar cada archivo |
| 2026-12-18 | Claude Code (Claude Sonnet 5.5) | Módulo METAR/TAF, scroll infinito y extracción del texto ICAO en el scraper, reintentos y trazas, script de fixtures, pruebas | Pendiente: el autor debe leer, ejecutar y poder explicar cada archivo |
| 2026-12-19 | Claude Code (Claude Sonnet 5.5) | Tablas del código Q, decodificador del mensaje ICAO, reglas del semáforo de riesgo, informe en español, CLI y modo offline, pruebas. Las tablas de códigos Q se escribieron de memoria de ICAO Doc 8126: pendientes de contrastar con la fuente | Pendiente: el autor debe leer, ejecutar y poder explicar cada archivo, y validar las tablas de `qcode.py` y los umbrales de `risk.py` |

Los commits asistidos por IA incluyen el trailer `Co-Authored-By`.

Datos: solo fuentes abiertas (FAA NOTAM Search, aviationweather.gov). Sin datos de patrocinadores
ni de aerolíneas.
