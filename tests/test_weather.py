import json
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

import pytest

from skybrief import weather
from skybrief.weather import WeatherError, fetch_weather, parse_metar, parse_taf

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def test_parse_metar_mslp():
    m = parse_metar(load("metar_MSLP.json"))
    assert m.station == "MSLP"
    assert m.flight_category == "VFR"
    assert m.visibility_sm == "6+"  # texto, no número
    assert m.wind_kt == 4 and m.wind_dir == 210
    assert m.observed_utc == datetime(2026, 12, 18, 23, 0, tzinfo=timezone.utc)
    assert m.raw.startswith("METAR MSLP")


def test_parse_metar_empty_is_none():
    assert parse_metar([]) is None


def test_parse_taf_kjfk():
    t = parse_taf(load("taf_KJFK.json"))
    assert t.station == "KJFK"
    assert t.raw.startswith("TAF")
    assert t.valid_from_utc < t.valid_to_utc
    assert t.issued_utc.tzinfo is not None


def test_to_dict_is_json_serializable():
    w = weather.Weather("MSLP", parse_metar(load("metar_MSLP.json")), parse_taf(load("taf_MSLP.json")))
    json.dumps(w.to_dict())


def test_fetch_weather_partial_failure(monkeypatch):
    def fake(kind, icao, **_):
        if kind == "metar":
            return load("metar_MSLP.json")
        raise WeatherError("taf: HTTP 500")

    monkeypatch.setattr(weather, "_get_json", fake)
    w = fetch_weather("mslp")
    assert w.metar is not None and w.taf is None
    assert any("taf" in e for e in w.errors)


def test_fetch_weather_unknown_station(monkeypatch):
    monkeypatch.setattr(weather, "_get_json", lambda *a, **k: [])
    w = fetch_weather("ZZZZ")
    assert w.metar is None and w.taf is None and len(w.errors) == 2


def test_get_json_retries_then_gives_up(monkeypatch):
    calls = []

    def boom(req, timeout):
        calls.append(1)
        raise urllib.error.URLError("sin red")

    monkeypatch.setattr(weather.urllib.request, "urlopen", boom)
    monkeypatch.setattr(weather.time, "sleep", lambda s: None)
    with pytest.raises(WeatherError):
        weather._get_json("metar", "MSLP", retries=3)
    assert len(calls) == 3


def test_get_json_client_error_does_not_retry(monkeypatch):
    calls = []

    def bad(req, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(req.full_url, 400, "bad", {}, None)

    monkeypatch.setattr(weather.urllib.request, "urlopen", bad)
    with pytest.raises(WeatherError):
        weather._get_json("metar", "MSLP")
    assert len(calls) == 1
