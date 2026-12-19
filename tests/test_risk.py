import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from skybrief.decoder import decode
from skybrief.fns import notam_from_record
from skybrief.models import Notam
from skybrief.offline import load_offline
from skybrief.risk import Level, assess_weather, build_briefing, classify
from skybrief.weather import Metar, Weather

FIX = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 19, 14, 0, tzinfo=timezone.utc)


def notam(qcode: str = "", body: str = "", start=None, end=None, number="A0001/26") -> Notam:
    icao = f"{number} NOTAMN\nQ) MHCC/{qcode}/IV/BO/A/000/999/1326N08903W005\nA) MSLP\nE) {body}" if qcode else ""
    return Notam("MSLP", number, "", start or NOW - timedelta(days=1), end, body, icao)


def level_of(qcode: str, body: str = "") -> Level:
    return classify(decode(notam(qcode, body)))[0]


# --- semáforo por NOTAM ----------------------------------------------------------------------

@pytest.mark.parametrize("qcode,body", [
    ("QMRLC", "RWY 13/31 CLSD"),     # pista cerrada
    ("QFALC", "AD CLSD"),            # aeródromo cerrado
    ("QMRXX", "RWY 13/31 CLSD"),     # cierre explícito en texto libre
    ("QFAAU", "AD NOT AVBL"),
])
def test_red_cases(qcode, body):
    assert level_of(qcode, body) is Level.RED


@pytest.mark.parametrize("qcode,body", [
    ("QMXLC", "TWY A CLSD"),         # calle de rodaje cerrada: no es pista
    ("QICAS", "ILS RWY 13 U/S"),     # ILS fuera de servicio
    ("QIGAS", "GP U/S"),
    ("QLPAS", "PAPI RWY 13 U/S"),
    ("QMRXX", "RWY 13 PAPI U/S"),    # algo de la pista, no la pista
    ("QMRHW", "WIP ON RWY 13"),      # obras
    ("QMDCH", "TORA RWY 13 REDUCED"),# distancias declaradas
    ("QPICH", "RNAV RWY 13 AMDT"),
    ("QWULW", "UNMANNED AIRCRAFT"),  # actividad en el espacio aéreo
    ("QRRCA", "AREA ACTIVATED"),
    ("QOBXX", "CRANE UNLGTD"),       # obstáculo sin luces
    ("QSTAS", "TWR NOT AVBL"),
])
def test_amber_cases(qcode, body):
    assert level_of(qcode, body) is Level.AMBER


@pytest.mark.parametrize("qcode,body", [
    ("QMRAK", "RWY 13 OPEN"),        # reanudó la operación normal
    ("QMRHV", "WORKS COMPLETED"),
    ("QICCN", "CANCELLED"),
    ("QFATT", "TRIGGER NOTAM"),      # informativo
    ("QOAXX", "AIS NOTICE"),
    ("QOBXX", "CRANE FLAGGED AND LGTD"),
    ("QMXCH", "TWY A RENAMED"),      # cambio sin degradación en calle de rodaje
])
def test_green_cases(qcode, body):
    assert level_of(qcode, body) is Level.GREEN


def test_plain_text_is_green_but_flagged_for_review():
    d = decode(notam("QSPXX", "APP PERSONNEL ON JOB TRAINING"))
    level, reason = classify(d)
    assert level is Level.GREEN and d.needs_review and "lectura" in reason


def test_closure_reason_mentions_partial_hint():
    assert "parcial" in classify(decode(notam("QMRLC", "RWY 13/31 CLSD EXC TKOF")))[1]


def test_taxiway_closure_never_red_even_if_text_says_closed_airport_word():
    assert level_of("QMXLC", "TWY A CLSD TO AIRPORT TRAFFIC") is Level.AMBER


# --- clima -------------------------------------------------------------------------------------

def metar(**kw) -> Metar:
    base = dict(station="KXXX", observed_utc=NOW - timedelta(minutes=20), raw="", flight_category="VFR",
                wind_dir=270, wind_kt=10, gust_kt=None, visibility_sm="10", temp_c=15.0, wx=None)
    base.update(kw)
    return Metar(**base)


def wx(m) -> Weather:
    return Weather("KXXX", m, None, [])


@pytest.mark.parametrize("kw,expected", [
    ({}, Level.GREEN),
    ({"flight_category": "MVFR"}, Level.GREEN),
    ({"flight_category": "IFR"}, Level.AMBER),
    ({"flight_category": "LIFR"}, Level.RED),
    ({"wx": "-TSRA"}, Level.AMBER),
    ({"wx": "FC"}, Level.RED),
    ({"wind_kt": 25}, Level.AMBER),
    ({"wind_kt": 15, "gust_kt": 35}, Level.RED),
    ({"wind_kt": 24}, Level.GREEN),
    ({"observed_utc": NOW - timedelta(hours=3)}, Level.AMBER),
])
def test_weather_levels(kw, expected):
    assert assess_weather(wx(metar(**kw)), NOW)[0] is expected


def test_weather_without_metar_is_not_evaluated_not_green():
    level, reasons = assess_weather(wx(None), NOW)
    assert level is None and "no evaluado" in reasons[0]


def test_weather_takes_worst_and_lists_every_reason():
    level, reasons = assess_weather(wx(metar(flight_category="IFR", wx="TS", wind_kt=30)), NOW)
    assert level is Level.AMBER and len(reasons) == 3


def test_weather_handles_missing_numeric_fields():
    assert assess_weather(wx(metar(wind_kt=None, gust_kt=None, wx=None, flight_category=None)), NOW)[0] is Level.GREEN


def test_real_metar_fixture_is_fresh_when_now_is_close():
    _, w = load_offline(FIX, "KJFK", with_weather=True)
    near = w.metar.observed_utc + timedelta(minutes=30)
    assert assess_weather(w, near)[0] is Level.GREEN
    assert assess_weather(w, near + timedelta(hours=5))[0] is Level.AMBER


# --- briefing --------------------------------------------------------------------------------

def test_briefing_filters_window_orders_by_level_and_counts():
    items = [
        notam("QMXCH", "TWY A RENAMED", number="G1/26"),                                   # verde
        notam("QMRLC", "RWY 13/31 CLSD", number="R1/26"),                                  # rojo
        notam("QICAS", "ILS U/S", number="A1/26"),                                         # ámbar
        notam("QMXLC", "TWY A CLSD", number="X1/26", end=NOW - timedelta(minutes=1)),      # vencido
        notam("QMXLC", "TWY B CLSD", number="F1/26", start=NOW + timedelta(hours=30)),     # fuera de ventana
        notam("QMRLC", "RWY 04 CLSD", number="U1/26", start=NOW + timedelta(hours=5)),     # próximo, rojo
    ]
    b = build_briefing("MSLP", items, now=NOW)
    assert [i.notam.number for i in b.items] == ["R1/26", "U1/26", "A1/26", "G1/26"]
    assert (b.expired, b.beyond_window) == (1, 1)
    assert b.overall is Level.RED
    assert {lvl.label: n for lvl, n in b.counts.items()} == {"ROJO": 2, "ÁMBAR": 1, "VERDE": 1}
    assert [i.upcoming for i in b.items] == [False, True, False, False]


def test_briefing_window_edges_are_inclusive_for_start_and_end():
    on_edge = notam("QMXLC", "TWY A CLSD", start=NOW + timedelta(hours=24), number="E1/26")
    ends_now = notam("QMXLC", "TWY A CLSD", end=NOW, number="E2/26")
    b = build_briefing("MSLP", [on_edge, ends_now], now=NOW)
    assert len(b.items) == 2


def test_permanent_notam_without_end_is_relevant():
    b = build_briefing("MSLP", [notam("QMXLC", "TWY A CLSD", end=None)], now=NOW)
    assert len(b.items) == 1


def test_overall_takes_the_worse_of_notams_and_weather():
    green = [notam("QMXCH", "TWY A RENAMED")]
    b = build_briefing("MSLP", green, wx(metar(flight_category="LIFR")), now=NOW)
    assert b.notam_level is Level.GREEN and b.weather_level is Level.RED and b.overall is Level.RED


def test_overall_with_unevaluated_weather_uses_notams_only():
    b = build_briefing("MSLP", [notam("QICAS", "ILS U/S")], wx(None), now=NOW)
    assert b.weather_level is None and b.overall is Level.AMBER


def test_empty_briefing_is_green():
    b = build_briefing("MSLP", [], now=NOW)
    assert b.overall is Level.GREEN and b.items == []


def test_real_fixtures_briefing():
    notams, _ = load_offline(FIX, "MSLP")
    b = build_briefing("MSLP", notams, now=NOW)
    assert (b.expired, b.beyond_window) == (1, 1)  # A2713/26 venció 03:30Z; A2545/26 inicia el 24 dic
    assert b.overall is Level.AMBER and b.needs_review == 1


def test_briefing_to_dict_is_json_and_keeps_notam_fields():
    notams, w = load_offline(FIX, "KJFK", with_weather=True)
    d = build_briefing("KJFK", notams, w, now=NOW).to_dict()
    text = json.dumps(d, ensure_ascii=False)
    assert d["overall"] in ("VERDE", "ÁMBAR", "ROJO") and "weather_level" in d
    first = d["notams"][0]
    assert {"number", "text", "icao_text", "decoded", "level", "level_reason", "upcoming"} <= set(first)
    assert json.loads(text)["icao"] == "KJFK"


def test_amber_items_are_ordered_by_operational_priority():
    items = [notam("QLEAS", "EDGE LGT U/S", number="L1/26"), notam("QICAS", "ILS U/S", number="N1/26"),
             notam("QMXLC", "TWY A CLSD", number="T1/26"), notam("QPIAU", "IAP NA", number="P1/26")]
    b = build_briefing("MSLP", items, now=NOW)
    assert [i.notam.number for i in b.items] == ["P1/26", "N1/26", "T1/26", "L1/26"]  # aproximación, ILS, rodaje, luces
