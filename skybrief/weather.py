"""METAR y TAF desde la API pública de aviationweather.gov (sin clave, sin costo).

La red (`_get_json`) está separada de la interpretación (`parse_metar`, `parse_taf`) para
poder probar el parser con respuestas reales guardadas en tests/fixtures.

Particularidades verificadas el 2026-12-18:
- Una estación desconocida responde HTTP 204 con cuerpo vacío (no un error).
- `visib` puede ser número o texto ("6+", "10+"); `wdir` puede ser número o "VRB".
- Las marcas de tiempo vienen como segundos Unix (UTC).
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .fns import validate_icao

API = "https://aviationweather.gov/api/data"
USER_AGENT = "skybrief-portfolio/0.1"


class WeatherError(RuntimeError):
    """Fallo al consultar o interpretar aviationweather.gov."""


def _ts(value) -> datetime | None:
    return datetime.fromtimestamp(value, tz=timezone.utc) if isinstance(value, (int, float)) else None


@dataclass(frozen=True)
class Metar:
    station: str
    observed_utc: datetime | None
    raw: str
    flight_category: str | None  # VFR / MVFR / IFR / LIFR (lo calcula la API)
    wind_dir: int | str | None  # grados o "VRB"
    wind_kt: int | None
    gust_kt: int | None
    visibility_sm: str | None  # texto: puede ser "6+"
    temp_c: float | None
    wx: str | None  # fenómenos: "TSRA", "FG", ...

    def to_dict(self) -> dict:
        d = self.__dict__.copy()
        d["observed_utc"] = self.observed_utc.isoformat() if self.observed_utc else None
        return d


@dataclass(frozen=True)
class Taf:
    station: str
    issued_utc: datetime | None
    valid_from_utc: datetime | None
    valid_to_utc: datetime | None
    raw: str

    def to_dict(self) -> dict:
        d = self.__dict__.copy()
        for k in ("issued_utc", "valid_from_utc", "valid_to_utc"):
            d[k] = d[k].isoformat() if d[k] else None
        return d


@dataclass(frozen=True)
class Weather:
    station: str
    metar: Metar | None
    taf: Taf | None
    errors: list[str] = field(default_factory=list)  # fallos parciales (p. ej. sin TAF)

    def to_dict(self) -> dict:
        return {
            "station": self.station,
            "metar": self.metar.to_dict() if self.metar else None,
            "taf": self.taf.to_dict() if self.taf else None,
            "errors": self.errors,
        }


def parse_metar(items: list[dict]) -> Metar | None:
    """Toma la lista JSON de la API y devuelve el METAR más reciente (o None si está vacía)."""
    if not items:
        return None
    m = max(items, key=lambda i: i.get("obsTime") or 0)
    visib = m.get("visib")
    return Metar(
        station=m.get("icaoId", ""),
        observed_utc=_ts(m.get("obsTime")),
        raw=m.get("rawOb", ""),
        flight_category=m.get("fltCat"),
        wind_dir=m.get("wdir"),
        wind_kt=m.get("wspd"),
        gust_kt=m.get("wgst"),
        visibility_sm=None if visib is None else str(visib),
        temp_c=m.get("temp"),
        wx=m.get("wxString"),
    )


def parse_taf(items: list[dict]) -> Taf | None:
    if not items:
        return None
    t = max(items, key=lambda i: i.get("validTimeFrom") or 0)
    return Taf(
        station=t.get("icaoId", ""),
        issued_utc=_ts_iso(t.get("issueTime")),
        valid_from_utc=_ts(t.get("validTimeFrom")),
        valid_to_utc=_ts(t.get("validTimeTo")),
        raw=t.get("rawTAF", ""),
    )


def _ts_iso(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _get_json(kind: str, icao: str, timeout: float = 15.0, retries: int = 3) -> list[dict]:
    """GET con reintentos y espera creciente (1 s, 2 s). 204 = sin datos → lista vacía."""
    url = f"{API}/{kind}?{urllib.parse.urlencode({'ids': icao, 'format': 'json'})}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                if resp.status == 204 or not body.strip():
                    return []
                return json.loads(body)
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code != 429:  # error del cliente: reintentar no ayuda
                raise WeatherError(f"{kind}: HTTP {e.code}") from e
            last = e
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last = e
        if attempt < retries - 1:
            time.sleep(2**attempt)
    raise WeatherError(f"{kind}: sin respuesta tras {retries} intentos ({last})") from last


def fetch_weather(icao: str) -> Weather:
    """METAR + TAF. Si uno falla, el otro se devuelve igual y el fallo queda en `errors`."""
    icao = validate_icao(icao)
    errors: list[str] = []
    metar = taf = None
    try:
        metar = parse_metar(_get_json("metar", icao))
        if metar is None:
            errors.append(f"Sin METAR para {icao}")
    except WeatherError as e:
        errors.append(str(e))
    try:
        taf = parse_taf(_get_json("taf", icao))
        if taf is None:
            errors.append(f"Sin TAF para {icao} (muchos aeropuertos no emiten)")
    except WeatherError as e:
        errors.append(str(e))
    return Weather(icao, metar, taf, errors)
