"""CLI: python -m skybrief MSLP [--weather] [--json] [--verbose]

Por defecto imprime el briefing en español con semáforo. `--raw` conserva el listado simple
del Día 2. `--fixtures DIR` usa archivos guardados en vez de la red (demo/pruebas sin Chrome).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone

from .fns import FnsError, fetch_notams, validate_icao
from .offline import load_offline
from .report import render
from .risk import DEFAULT_WINDOW_HOURS, build_briefing
from .weather import fetch_weather


def _parse_now(value: str) -> datetime:
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        raise argparse.ArgumentTypeError(f"fecha inválida: {value!r} (ej. 2026-12-19T14:00Z)") from None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="skybrief", description="Briefing de NOTAMs y clima de un aeropuerto")
    p.add_argument("icao_code", metavar="ICAO", help="Código de ubicación, ej. MSLP, KJFK")
    p.add_argument("--json", action="store_true", help="Salida en JSON")
    p.add_argument("--weather", action="store_true", help="Incluir METAR y TAF (aviationweather.gov)")
    p.add_argument("--verbose", "-v", action="store_true", help="Listar también los NOTAMs de nivel verde")
    p.add_argument("--icao", action="store_true", help="Mostrar el mensaje ICAO completo de cada NOTAM")
    p.add_argument("--raw", action="store_true", help="Listado simple sin decodificar ni semáforo (Día 2)")
    p.add_argument("--window", type=int, default=DEFAULT_WINDOW_HOURS, metavar="H",
                   help=f"Horas hacia adelante a considerar (por defecto {DEFAULT_WINDOW_HOURS})")
    p.add_argument("--now", type=_parse_now, metavar="ISO",
                   help="Hora de referencia UTC, ej. 2026-12-19T14:00Z (por defecto, ahora)")
    p.add_argument("--fixtures", metavar="DIR", help="Leer NOTAMs/clima de archivos en DIR en vez de la red")
    p.add_argument("--trace-dir", metavar="DIR", help="Guardar una traza de Playwright en DIR si falla")
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # consola/redirección cp1252: no fallar por un carácter
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    args = _build_parser().parse_args(argv)
    if args.window < 1:
        print("Error: --window debe ser al menos 1 hora", file=sys.stderr)
        return 1

    try:
        icao = validate_icao(args.icao_code)
        if args.fixtures:
            notams, wx = load_offline(args.fixtures, icao, with_weather=args.weather)
        else:
            notams = fetch_notams(icao, trace_dir=args.trace_dir)
            wx = fetch_weather(icao) if args.weather else None  # nunca lanza: los fallos van en wx.errors
    except (ValueError, FnsError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    if args.raw:
        return _print_raw(icao, notams, wx, args)

    briefing = build_briefing(icao, notams, wx, now=args.now, window_hours=args.window)
    if args.json:
        print(json.dumps(briefing.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(render(briefing, verbose=args.verbose, show_icao=args.icao))
    return 0


def _print_raw(icao, notams, wx, args) -> int:
    if args.json:
        out = {"icao": icao, "notams": [n.to_dict() for n in notams]}
        if wx:
            out["weather"] = wx.to_dict()
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    if wx:
        print(f"== Clima {wx.station} ==")
        if wx.metar:
            print(f"METAR ({wx.metar.flight_category or '?'}): {wx.metar.raw}")
        if wx.taf:
            print(f"TAF: {wx.taf.raw}")
        for e in wx.errors:
            print(f"  aviso: {e}")
        print()
    print(f"{icao}: {len(notams)} NOTAM(s)")
    for n in notams:
        end = n.end_utc.strftime("%Y-%m-%d %H:%MZ") if n.end_utc else "PERM"
        print(f"- {n.number:<10} [{n.notam_class}] hasta {end}\n    {n.text}")
        if args.icao and n.icao_text:
            print("    " + n.icao_text.replace("\n", "\n    "))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
