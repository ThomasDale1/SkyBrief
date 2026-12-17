"""Scraper de FAA NOTAM Search (FNS) con Selenium.

Flujo del sitio (verificado 2026-12-17):
1. La página inicial muestra un aviso; hay que pulsar "I've read and understood...".
2. Aparece el formulario: input `designatorsForLocation` + botón "Search".
3. Los resultados se renderizan con AngularJS en filas `tr.resultRow`; cada celda de dato
   lleva `title="Campo=Valor"` y la última celda contiene la condición (texto del NOTAM).

Nota: FNS responde "Access Denied" a Chrome headless, así que se usa ventana visible.
"""
from __future__ import annotations

import re
from contextlib import contextmanager

from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from .models import Notam, parse_fns_datetime

FNS_URL = "https://notams.aim.faa.gov/notamSearch/"
_ICAO = re.compile(r"^[A-Z0-9]{3,4}$")
_FOUND = re.compile(r"(\d+)\s+NOTAM\(s\)\s+found", re.I)


class FnsError(RuntimeError):
    """Fallo al obtener o leer resultados de FNS."""


def validate_icao(code: str) -> str:
    code = (code or "").strip().upper()
    if not _ICAO.match(code):
        raise ValueError(f"Código de ubicación inválido: {code!r} (ej.: MSLP, KJFK)")
    return code


@contextmanager
def chrome_driver(headless: bool = False):
    opts = Options()
    opts.add_argument("--window-size=1400,1000")
    if headless:  # FNS suele bloquearlo; se deja como opción para probar
        opts.add_argument("--headless=new")
    driver = webdriver.Chrome(options=opts)  # Selenium Manager descarga chromedriver
    try:
        yield driver
    finally:
        driver.quit()


def _row_to_notam(row, location_fallback: str) -> Notam:
    fields: dict[str, str] = {}
    cells = row.find_elements(By.TAG_NAME, "td")
    for cell in cells:
        title = cell.get_attribute("title") or ""
        if "=" in title:
            key, _, value = title.partition("=")
            fields[key.strip()] = value.strip()
    text = " ".join(cells[-1].text.split()) if cells else ""
    return Notam(
        location=fields.get("Location", location_fallback),
        number=fields.get("Number", ""),
        notam_class=fields.get("Class", ""),
        start_utc=parse_fns_datetime(fields.get("Start Date UTC", "")),
        end_utc=parse_fns_datetime(fields.get("End Date UTC", "")),
        text=text,
    )


def fetch_notams(icao: str, driver=None, timeout: int = 45) -> list[Notam]:
    """Busca los NOTAMs de un aeropuerto/ubicación. Abre su propio Chrome si no se pasa driver."""
    icao = validate_icao(icao)
    if driver is None:
        with chrome_driver() as d:
            return fetch_notams(icao, driver=d, timeout=timeout)

    wait = WebDriverWait(driver, timeout)
    driver.get(FNS_URL)
    if "access denied" in driver.title.lower():
        raise FnsError("FNS devolvió 'Access Denied' (¿modo headless o IP bloqueada?)")

    # 1) Aceptar el aviso inicial
    try:
        accept = wait.until(lambda d: next(
            (b for b in d.find_elements(By.TAG_NAME, "button") if "understood" in b.text.lower()), None))
        accept.click()
    except TimeoutException as e:
        raise FnsError("No apareció el botón de aceptación del aviso de FNS") from e

    # 2) Rellenar y enviar la búsqueda
    try:
        box = wait.until(lambda d: d.find_element(By.NAME, "designatorsForLocation"))
        wait.until(lambda d: box.is_displayed())
    except TimeoutException as e:
        raise FnsError("No apareció el formulario de búsqueda de FNS") from e
    box.clear()
    box.send_keys(icao)
    search = next(b for b in driver.find_elements(By.CSS_SELECTOR, "button.btn-primary")
                  if b.text.strip().lower() == "search")
    search.click()

    # 3) Esperar el banner "N NOTAM(s) found" (cubre también N = 0)
    try:
        wait.until(lambda d: _FOUND.search(d.find_element(By.TAG_NAME, "body").text))
    except TimeoutException as e:
        raise FnsError("FNS no devolvió resultados a tiempo") from e

    expected = int(_FOUND.search(driver.find_element(By.TAG_NAME, "body").text).group(1))
    rows = driver.find_elements(By.CSS_SELECTOR, "tr.resultRow")
    notams = [_row_to_notam(r, icao) for r in rows]
    if len(notams) != expected:
        raise FnsError(f"FNS indica {expected} NOTAMs pero se leyeron {len(notams)} filas")
    return notams
