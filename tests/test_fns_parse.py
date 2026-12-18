import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from skybrief.fns import notam_from_record, validate_icao

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


def test_mslp_fixture_parses_all_records():
    notams = [notam_from_record(r, "MSLP") for r in load("fns_MSLP.json")]
    assert len(notams) == 6
    first = notams[0]
    assert first.number == "V0330/26"
    assert first.notam_class == "Military"
    assert first.start_utc == datetime(2026, 12, 16, 19, 15, tzinfo=timezone.utc)
    assert first.end_utc == datetime(2027, 7, 10, 23, 59, tzinfo=timezone.utc)
    assert first.text.startswith("[US DOD PROCEDURAL NOTAM]")


def test_icao_text_is_normalized_and_has_q_line():
    n = notam_from_record(load("fns_MSLP.json")[0])
    assert "\r" not in n.icao_text
    assert n.icao_text.startswith("V0330/26 NOTAMN")
    assert "Q) MHCC/QPIAU" in n.icao_text  # la línea Q la usará el decodificador (Día 3)


def test_whitespace_only_icao_becomes_empty():
    recs = [r for r in load("fns_KJFK.json") if r["notamNumber"] == "LTA-N90-129"]
    assert recs[0]["icaoMessage"].strip() == ""  # el fixture conserva el dato crudo
    assert notam_from_record(recs[0]).icao_text == ""


def test_estimated_end_suffix_and_location_from_icao_id():
    n = notam_from_record(next(r for r in load("fns_KJFK.json") if r["notamNumber"] == "6/1511"))
    assert n.location == "KJFK"
    assert n.end_utc == datetime(2028, 6, 29, 16, 56, tzinfo=timezone.utc)


def test_missing_fields_do_not_crash():
    n = notam_from_record({}, location_fallback="MSLP")
    assert n.location == "MSLP" and n.number == "" and n.start_utc is None and n.icao_text == ""


def test_perm_end_date_is_none():
    n = notam_from_record({"notamNumber": "X1", "startDate": "01/01/2026 0000", "endDate": "PERM"})
    assert n.end_utc is None and n.is_active(datetime(2030, 1, 1, tzinfo=timezone.utc))


def test_to_dict_includes_icao_text():
    d = notam_from_record(load("fns_MSLP.json")[0]).to_dict()
    assert "icao_text" in d
    json.dumps(d)


@pytest.mark.parametrize("bad", ["", "MS", "MSLP1X", "MS LP", "MS-P"])
def test_validate_icao_rejects(bad):
    with pytest.raises(ValueError):
        validate_icao(bad)


def test_validate_icao_normalizes():
    assert validate_icao(" mslp ") == "MSLP"
