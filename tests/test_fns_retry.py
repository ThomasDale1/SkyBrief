import pytest

from skybrief import fns
from skybrief.fns import FnsBlocked, FnsError, fetch_notams


class DummyPage:  # fetch_notams solo la pasa a _search_once, que aquí se sustituye
    pass


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    waits = []
    monkeypatch.setattr(fns.time, "sleep", waits.append)
    return waits


def test_retries_then_succeeds(monkeypatch, no_sleep):
    calls = []

    def flaky(page, icao, timeout_ms):
        calls.append(icao)
        if len(calls) < 3:
            raise FnsError("timeout")
        return ["ok"]

    monkeypatch.setattr(fns, "_search_once", flaky)
    assert fetch_notams("mslp", page=DummyPage()) == ["ok"]
    assert calls == ["MSLP"] * 3
    assert no_sleep == [2, 4]  # espera creciente


def test_gives_up_after_attempts(monkeypatch):
    monkeypatch.setattr(fns, "_search_once", lambda *a: (_ for _ in ()).throw(FnsError("boom")))
    with pytest.raises(FnsError, match="tras 3 intentos"):
        fetch_notams("MSLP", page=DummyPage())


def test_blocked_is_not_retried(monkeypatch, no_sleep):
    calls = []

    def blocked(*a):
        calls.append(1)
        raise FnsBlocked("Access Denied")

    monkeypatch.setattr(fns, "_search_once", blocked)
    with pytest.raises(FnsBlocked):
        fetch_notams("MSLP", page=DummyPage())
    assert len(calls) == 1 and no_sleep == []


def test_invalid_icao_fails_before_any_attempt(monkeypatch):
    monkeypatch.setattr(fns, "_search_once", lambda *a: pytest.fail("no debe llamarse"))
    with pytest.raises(ValueError):
        fetch_notams("??", page=DummyPage())
