import json
from pathlib import Path

import pytest

from skybrief.__main__ import main

FIX = str(Path(__file__).parent / "fixtures")
BASE = ["--fixtures", FIX, "--now", "2026-12-19T14:00Z"]


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_default_output_is_spanish_briefing_with_traffic_light(capsys):
    code, out, _ = run(capsys, "MSLP", *BASE)
    assert code == 0
    assert "SEMÁFORO GLOBAL: ÁMBAR" in out
    assert "== ÁMBAR (3) ==" in out and "REQUIEREN LECTURA" in out
    assert "Clima:  no consultado" in out
    assert "14 CFR 91.103" in out


def test_weather_flag_adds_metar_and_level(capsys):
    _, out, _ = run(capsys, "KJFK", "--weather", *BASE)
    assert "== Clima KJFK ==" in out and "METAR (VFR)" in out and "METAR desactualizado" in out


def test_verbose_lists_green_items(capsys):
    _, brief, _ = run(capsys, "KJFK", *BASE)
    _, full, _ = run(capsys, "KJFK", "-v", *BASE)
    assert "(usa --verbose" in brief and "(usa --verbose" not in full
    assert "07/188" in full and "07/188" not in brief


def test_json_briefing(capsys):
    code, out, _ = run(capsys, "KJFK", "--json", "--weather", *BASE)
    data = json.loads(out)
    assert code == 0 and data["icao"] == "KJFK" and data["window_hours"] == 24
    assert data["counts"]["ÁMBAR"] == 4 and data["weather"]["station"] == "KJFK"
    assert all("decoded" in n for n in data["notams"])


def test_raw_keeps_the_day2_listing(capsys):
    code, out, _ = run(capsys, "MSLP", "--raw", *BASE)
    assert code == 0 and out.startswith("MSLP: 6 NOTAM(s)") and "SEMÁFORO" not in out


def test_raw_json_keeps_the_day2_shape(capsys):
    _, out, _ = run(capsys, "MSLP", "--raw", "--json", *BASE)
    assert set(json.loads(out)) == {"icao", "notams"}


def test_window_changes_what_is_relevant(capsys):
    _, small, _ = run(capsys, "MSLP", "--json", "--window", "1", *BASE)
    _, big, _ = run(capsys, "MSLP", "--json", "--window", "240", *BASE)
    assert json.loads(big)["excluded"]["beyond_window"] < json.loads(small)["excluded"]["beyond_window"] or \
        len(json.loads(big)["notams"]) > len(json.loads(small)["notams"])


def test_icao_flag_prints_raw_icao_message(capsys):
    _, out, _ = run(capsys, "MSLP", "--icao", *BASE)
    assert "ICAO:" in out and "Q) MHCC/QPIAU" in out


def test_invalid_icao_returns_1(capsys):
    code, _, err = run(capsys, "MS", *BASE)
    assert code == 1 and err.startswith("Error:")


def test_missing_fixture_returns_1(capsys):
    code, _, err = run(capsys, "ZZZZ", *BASE)
    assert code == 1 and "fns_ZZZZ.json" in err


def test_bad_window_returns_1(capsys):
    code, _, err = run(capsys, "MSLP", "--window", "0", *BASE)
    assert code == 1 and "--window" in err


def test_bad_now_is_an_argument_error():
    with pytest.raises(SystemExit) as e:
        main(["MSLP", "--fixtures", FIX, "--now", "ayer"])
    assert e.value.code == 2


def test_naive_now_is_taken_as_utc(capsys):
    _, out, _ = run(capsys, "MSLP", "--fixtures", FIX, "--now", "2026-12-19T14:00")
    assert "2026-12-19 14:00Z" in out


def test_long_sections_are_collapsed_unless_verbose(tmp_path, capsys):
    recs = [{"notamNumber": f"A{n:04d}/26", "icaoId": "MSLP", "featureName": "Aerodrome",
             "startDate": "12/01/2026 0000", "endDate": "PERM", "traditionalMessageFrom4thWord": f"TWY T{n % 9} CLSD",
             "icaoMessage": f"A{n:04d}/26 NOTAMN\nQ) MHCC/QMXLC/IV/M/A/000/999/1326N08903W005\nA) MSLP\nE) TWY T{n % 9} CLSD"}
            for n in range(14)]
    (tmp_path / "fns_MSLP.json").write_text(json.dumps(recs), encoding="utf-8")
    _, brief, _ = run(capsys, "MSLP", "--fixtures", str(tmp_path), "--now", "2026-12-19T14:00Z")
    _, full, _ = run(capsys, "MSLP", "--fixtures", str(tmp_path), "--now", "2026-12-19T14:00Z", "-v")
    assert "== ÁMBAR (14) ==" in brief and "... 4 más, en una línea" in brief
    assert brief.count("Cómo se decodificó") == 10 and full.count("Cómo se decodificó") == 14
