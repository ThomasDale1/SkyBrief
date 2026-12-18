"""CLI: python -m skybrief MSLP [--json]"""
from __future__ import annotations

import argparse
import json
import sys

from .fns import FnsError, fetch_notams, validate_icao
from .weather import fetch_weather


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="skybrief", description="NOTAMs de un aeropuerto (FAA NOTAM Search)")
    p.add_argument("icao_code", metavar="ICAO", help="Código de ubicación, ej. MSLP, KJFK")
    p.add_argument("--json", action="store_true", help="Salida en JSON")
    p.add_argument("--weather", action="store_true", help="Incluir METAR y TAF (aviationweather.gov)")
    p.add_argument("--icao", action="store_true", help="Mostrar el mensaje ICAO completo de cada NOTAM")
    p.add_argument("--trace-dir", metavar="DIR", help="Guardar una traza de Playwright en DIR si falla")
    args = p.parse_args(argv)

    try:
        icao = validate_icao(args.icao_code)
        notams = fetch_notams(icao, trace_dir=args.trace_dir)
    except (ValueError, FnsError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    wx = fetch_weather(icao) if args.weather else None  # nunca lanza: los fallos van en wx.errors

    if args.json:
        out = {"icao": icao, "notams": [n.to_dict() for n in notams]}
        if wx:
            out["weather"] = wx.to_dict()
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    if wx:
        _print_weather(wx)
    print(f"{icao}: {len(notams)} NOTAM(s)")
    for n in notams:
        end = n.end_utc.strftime("%Y-%m-%d %H:%MZ") if n.end_utc else "PERM"
        print(f"- {n.number:<10} [{n.notam_class}] hasta {end}\n    {n.text}")
        if args.icao and n.icao_text:
            print("    " + n.icao_text.replace("\n", "\n    "))
    return 0


def _print_weather(wx) -> None:
    print(f"== Clima {wx.station} ==")
    if wx.metar:
        print(f"METAR ({wx.metar.flight_category or '?'}): {wx.metar.raw}")
    if wx.taf:
        print(f"TAF: {wx.taf.raw}")
    for e in wx.errors:
        print(f"  aviso: {e}")
    print()

if __name__ == "__main__":
    raise SystemExit(main())
