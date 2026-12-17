from datetime import datetime, timezone

from skybrief.models import Notam, parse_fns_datetime


def test_parse_basic_date():
    assert parse_fns_datetime("12/16/2026 1915") == datetime(2026, 12, 16, 19, 15, tzinfo=timezone.utc)


def test_parse_estimated_suffix_is_ignored():
    assert parse_fns_datetime("01/06/2027 2359 EST") == datetime(2027, 1, 6, 23, 59, tzinfo=timezone.utc)


def test_parse_perm_and_empty_are_none():
    assert parse_fns_datetime("PERM") is None
    assert parse_fns_datetime("") is None


def _notam(start, end):
    return Notam("MSLP", "A1/26", "International", start, end, "TEXT")


def test_is_active_window():
    now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)
    s = datetime(2026, 12, 17, 8, 0, tzinfo=timezone.utc)
    e = datetime(2026, 12, 19, 3, 30, tzinfo=timezone.utc)
    assert _notam(s, e).is_active(now)
    assert not _notam(datetime(2026, 12, 18, tzinfo=timezone.utc), e).is_active(now)  # aún no empieza
    assert not _notam(s, datetime(2026, 12, 17, 11, 0, tzinfo=timezone.utc)).is_active(now)  # ya terminó
    assert _notam(s, None).is_active(now)  # permanente


def test_to_dict_serializes_dates():
    d = _notam(datetime(2026, 12, 17, tzinfo=timezone.utc), None).to_dict()
    assert d["start_utc"].startswith("2026-12-17")
    assert d["end_utc"] is None
