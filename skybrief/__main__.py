"""CLI: python -m skybrief MSLP [--json]"""
from __future__ import annotations

import argparse
import json
import sys

from .fns import FnsError, fetch_notams, validate_icao


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="skybrief", description="NOTAMs de un aeropuerto (FAA NOTAM Search)")
    p.add_argument("icao", help="Código de ubicación, ej. MSLP, KJFK")
    p.add_argument("--json", action="store_true", help="Salida en JSON")
    args = p.parse_args(argv)

    try:
        icao = validate_icao(args.icao)
        notams = fetch_notams(icao)
    except (ValueError, FnsError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps([n.to_dict() for n in notams], ensure_ascii=False, indent=2))
        return 0

    print(f"{icao}: {len(notams)} NOTAM(s)")
    for n in notams:
        end = n.end_utc.strftime("%Y-%m-%d %H:%MZ") if n.end_utc else "PERM"
        print(f"- {n.number:<10} [{n.notam_class}] hasta {end}\n    {n.text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
