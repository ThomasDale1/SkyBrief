"""Scraper de FAA NOTAM Search (FNS) con Playwright.

Flujo del sitio (verificado 2026-12-17):
1. La página inicial muestra un aviso; hay que pulsar "I've read and understood...".
2. Aparece el formulario: input `designatorsForLocation` + botón "Search".
3. Los resultados se renderizan con AngularJS en filas `tr.resultRow`; cada celda de dato
   lleva `title="Campo=Valor"` y la última celda contiene la condición (texto del NOTAM).

Nota: FNS responde "Access Denied" a Chrome headless, así que se usa ventana visible y el
Chrome instalado en el sistema (channel="chrome"), sin descargar navegadores.
"""
from __future__ import annotations

import re
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import Page, TimeoutError as PlaywrightTimeout, sync_playwright

from .models import Notam, parse_fns_datetime

FNS_URL = "https://notams.aim.faa.gov/notamSearch/"
_ICAO = re.compile(r"^[A-Z0-9]{3,4}$")
_FOUND = re.compile(r"(\d+)\s+NOTAM\(s\)\s+found", re.I)

# Extrae, por fila, los pares title="Campo=Valor" y el texto de la última celda.
_ROWS_JS = """
rows => rows.map(r => {
  const cells = [...r.querySelectorAll('td')];
  const fields = {};
  for (const c of cells) {
    const t = c.getAttribute('title') || '';
    const i = t.indexOf('=');
    if (i > 0) fields[t.slice(0, i).trim()] = t.slice(i + 1).trim();
  }
  return {fields, text: cells.length ? cells[cells.length - 1].innerText : ''};
})
"""


# Lee el modelo de datos que la propia página usa para pintar la tabla (scope de AngularJS,
# `globalScope.notams`). Trae el mensaje ICAO completo y no exige un clic por NOTAM.
# Devuelve null si la página no expone `angular` (entonces se usa el DOM como respaldo).
_RECORD_KEYS = [
    "facilityDesignator", "icaoId", "notamNumber", "featureName", "startDate", "endDate",
    "icaoMessage", "traditionalMessage", "traditionalMessageFrom4thWord", "status", "cancelledOrExpired",
]
_RECORDS_JS = """
keys => {
  if (typeof angular === 'undefined') return null;
  const row = document.querySelector('tr.resultRow');
  const scope = row && angular.element(row).scope();
  const list = scope && scope.globalScope && scope.globalScope.notams;
  if (!Array.isArray(list)) return null;
  return list.map(n => Object.fromEntries(keys.map(k => [k, n[k] ?? null])));
}
"""


class FnsError(RuntimeError):
    """Fallo al obtener o leer resultados de FNS."""


class FnsBlocked(FnsError):
    """FNS rechazó la sesión ("Access Denied"). No se reintenta: insistir no ayuda."""


def validate_icao(code: str) -> str:
    code = (code or "").strip().upper()
    if not _ICAO.match(code):
        raise ValueError(f"Código de ubicación inválido: {code!r} (ej.: MSLP, KJFK)")
    return code


@contextmanager
def browser_page(headless: bool = False, trace_dir: Path | str | None = None):
    """Abre Chrome (el instalado en el sistema) y entrega una página. headless suele ser bloqueado.

    Con `trace_dir`, graba una traza de Playwright (capturas + DOM + red) y la guarda en
    `trace_dir/trace-<fecha>.zip` SOLO si el bloque falla. Se abre con `playwright show-trace`.
    """
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=headless)
        try:
            context = browser.new_context(viewport={"width": 1400, "height": 1000})
            if trace_dir:
                context.tracing.start(screenshots=True, snapshots=True)
            page = context.new_page()
            try:
                yield page
            except BaseException:
                if trace_dir:
                    Path(trace_dir).mkdir(parents=True, exist_ok=True)
                    name = f"trace-{datetime.now():%Y%m%d-%H%M%S}.zip"
                    context.tracing.stop(path=str(Path(trace_dir) / name))
                    trace_dir = None  # ya guardada
                raise
            finally:
                if trace_dir:
                    context.tracing.stop()  # éxito: descartar
        finally:
            browser.close()


def notam_from_record(rec: dict, location_fallback: str = "") -> Notam:
    """Convierte un registro del scope de FNS (ver `_RECORD_KEYS`) en un `Notam`. Función pura."""
    text = rec.get("traditionalMessageFrom4thWord") or rec.get("traditionalMessage") or ""
    return Notam(
        location=rec.get("icaoId") or rec.get("facilityDesignator") or location_fallback,
        number=rec.get("notamNumber") or "",
        notam_class=(rec.get("featureName") or "").strip(),
        start_utc=parse_fns_datetime(rec.get("startDate") or ""),
        end_utc=parse_fns_datetime(rec.get("endDate") or ""),
        text=" ".join(text.split()),
        icao_text=(rec.get("icaoMessage") or "").replace("\r\n", "\n").strip(),
    )


def _to_notam(raw: dict, location_fallback: str) -> Notam:
    f = raw["fields"]
    return Notam(
        location=f.get("Location", location_fallback),
        number=f.get("Number", ""),
        notam_class=f.get("Class", ""),
        start_utc=parse_fns_datetime(f.get("Start Date UTC", "")),
        end_utc=parse_fns_datetime(f.get("End Date UTC", "")),
        text=" ".join(raw["text"].split()),
    )


def _load_all_rows(page: Page, expected: int, max_stalls: int = 4) -> None:
    """FNS carga 30 filas por vez (ngInfiniteScroll: `loadMore()`). Se desplaza hasta la última
    fila para disparar la siguiente carga y se repite hasta tener `expected` filas.

    Termina por tres vías: se alcanzó el total; no hubo progreso `max_stalls` veces seguidas
    (se deja que el llamador detecte la discrepancia); o se superó un tope de vueltas.
    """
    rows = page.locator("tr.resultRow")
    count, stalls = rows.count(), 0
    for _ in range(expected // 10 + 10):  # tope de seguridad, nunca bucle infinito
        if count >= expected or stalls >= max_stalls:
            return
        rows.last.scroll_into_view_if_needed()
        page.mouse.wheel(0, 4000)  # por si el contenedor es el que hace scroll
        try:
            page.wait_for_function(
                "n => document.querySelectorAll('tr.resultRow').length > n", arg=count, timeout=5_000
            )
        except PlaywrightTimeout:
            stalls += 1
        new = rows.count()
        stalls = 0 if new > count else stalls
        count = new


def _search_once(page: Page, icao: str, timeout_ms: int) -> list[Notam]:
    """Un intento completo de búsqueda. Todo fallo de Playwright sale como `FnsError`."""
    page.set_default_timeout(timeout_ms)
    try:
        page.goto(FNS_URL)
        if "access denied" in page.title().lower():
            raise FnsBlocked("FNS devolvió 'Access Denied' (¿modo headless o IP bloqueada?)")

        # 1) Aceptar el aviso inicial
        page.get_by_role("button", name=re.compile("understood", re.I)).click()

        # 2) Rellenar y enviar la búsqueda
        page.locator("input[name=designatorsForLocation]").fill(icao)
        page.locator("button.btn-primary", has_text=re.compile(r"^\s*Search\s*$")).click()

        # 3) Esperar el banner "N NOTAM(s) found" (cubre también N = 0)
        page.get_by_text(_FOUND).first.wait_for()
        found = _FOUND.search(page.locator("body").inner_text())
        if not found:
            raise FnsError("No se pudo leer el total de NOTAMs del banner")
        expected = int(found.group(1))

        # 4) Cargar todas las filas (scroll infinito) y extraer
        _load_all_rows(page, expected)
        records = page.evaluate(_RECORDS_JS, _RECORD_KEYS)
        if records is not None:
            notams = [notam_from_record(r, icao) for r in records]
        else:  # respaldo: leer la tabla (sin texto ICAO)
            raw_rows = page.locator("tr.resultRow").evaluate_all(_ROWS_JS)
            notams = [_to_notam(r, icao) for r in raw_rows]
    except PlaywrightTimeout as e:
        raise FnsError(f"FNS no respondió a tiempo: {str(e).splitlines()[0]}") from e
    except PlaywrightError as e:
        raise FnsError(f"Error de navegador: {str(e).splitlines()[0]}") from e

    if len(notams) != expected:
        raise FnsError(f"FNS indica {expected} NOTAMs pero se leyeron {len(notams)} filas")
    return notams


def fetch_notams(
    icao: str,
    page: Page | None = None,
    timeout_ms: int = 45_000,
    attempts: int = 3,
    trace_dir: Path | str | None = None,
) -> list[Notam]:
    """Busca los NOTAMs de una ubicación, con reintentos (espera 2 s, 4 s, ...).

    Abre su propio Chrome si no se pasa `page`; en ese caso `trace_dir` guarda una traza si
    todos los intentos fallan. `FnsBlocked` y los errores de validación no se reintentan.
    """
    icao = validate_icao(icao)
    if page is None:
        with browser_page(trace_dir=trace_dir) as p:
            return fetch_notams(icao, page=p, timeout_ms=timeout_ms, attempts=attempts)

    last: FnsError | None = None
    for i in range(attempts):
        try:
            return _search_once(page, icao, timeout_ms)
        except FnsBlocked:
            raise
        except FnsError as e:
            last = e
            if i < attempts - 1:
                time.sleep(2 ** (i + 1))
    raise FnsError(f"{last} (tras {attempts} intentos)") from last
