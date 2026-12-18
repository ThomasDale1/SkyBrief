"""Guarda los registros crudos de FNS para un aeropuerto como fixture JSON (requiere red y Chrome).

    python tools/capture_fixture.py MSLP tests/fixtures/fns_MSLP.json
    python tools/capture_fixture.py KJFK tests/fixtures/fns_KJFK.json --limit 8

Así las pruebas corren sin red: FNS bloquea Chrome headless, por lo que no puede usarse en CI.
Los fixtures son datos públicos de FNS (NOTAMs); no contienen información personal.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from skybrief import fns  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("icao")
    ap.add_argument("out", type=Path)
    ap.add_argument("--limit", type=int, default=0, help="guardar solo N registros, variados (0 = todos)")
    args = ap.parse_args()

    icao = fns.validate_icao(args.icao)
    with fns.browser_page() as page:
        page.set_default_timeout(45_000)
        page.goto(fns.FNS_URL)
        page.get_by_role("button", name=re.compile("understood", re.I)).click()
        page.locator("input[name=designatorsForLocation]").fill(icao)
        page.locator("button.btn-primary", has_text=re.compile(r"^\s*Search\s*$")).click()
        page.get_by_text(fns._FOUND).first.wait_for()
        expected = int(fns._FOUND.search(page.locator("body").inner_text()).group(1))
        fns._load_all_rows(page, expected)
        records = page.evaluate(fns._RECORDS_JS, fns._RECORD_KEYS)

    if records is None:
        print("La página no expone el scope de AngularJS", file=sys.stderr)
        return 1
    if args.limit:
        records = _diverse(records, args.limit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(records)} registros -> {args.out}")
    return 0


def _diverse(records: list[dict], n: int) -> list[dict]:
    """Elige N registros cubriendo clases distintas y con/sin mensaje ICAO."""
    chosen: list[dict] = []
    seen: set[tuple] = set()
    for r in records:
        key = (r.get("featureName"), bool((r.get("icaoMessage") or "").strip()))
        if key not in seen:
            seen.add(key)
            chosen.append(r)
    for r in records:  # completar hasta N con los primeros restantes
        if len(chosen) >= n:
            break
        if r not in chosen:
            chosen.append(r)
    return chosen[:n]


if __name__ == "__main__":
    raise SystemExit(main())
