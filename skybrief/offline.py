"""Modo offline: lee NOTAMs y clima de archivos guardados (tests/fixtures) en vez de la red.

Sirve para demos y pruebas sin Chrome ni internet. Nombres esperados en el directorio:
  fns_<ICAO>.json, metar_<ICAO>.json, taf_<ICAO>.json (respuestas crudas de FNS y de la API).
"""
from __future__ import annotations

import json
from pathlib import Path

from .fns import notam_from_record
from .models import Notam
from .weather import Weather, parse_metar, parse_taf


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_offline(directory: str | Path, icao: str, with_weather: bool = False) -> tuple[list[Notam], Weather | None]:
    d = Path(directory)
    fns = d / f"fns_{icao}.json"
    if not fns.is_file():
        raise FileNotFoundError(f"No existe {fns}")
    notams = [notam_from_record(r, icao) for r in _load(fns)]
    if not with_weather:
        return notams, None
    errors: list[str] = []
    metar = taf = None
    for kind, parse in (("metar", parse_metar), ("taf", parse_taf)):
        f = d / f"{kind}_{icao}.json"
        if f.is_file():
            result = parse(_load(f))
            if kind == "metar":
                metar = result
            else:
                taf = result
        else:
            errors.append(f"Sin archivo {f.name}")
    return notams, Weather(icao, metar, taf, errors)
