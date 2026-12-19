"""Briefing en texto plano, en español, a partir de un `Briefing` (risk.py).

Solo caracteres que existen en cp1252 (acentos, ·, —): así no falla al redirigir la salida
en la consola de Windows. Sin emojis.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime

from . import qcode as q
from .risk import AssessedNotam, Briefing, Level

_FMT = "%Y-%m-%d %H:%MZ"
MAX_DETAIL = 10  # por sección: más allá se listan en una línea (con --verbose, todos en detalle)


def _dt(d: datetime | None, none: str = "PERM") -> str:
    return d.strftime(_FMT) if d else none


def render(b: Briefing, verbose: bool = False, show_icao: bool = False) -> str:
    out: list[str] = []
    out.append(f"SkyBrief {b.icao} — {b.generated_utc.strftime(_FMT)} (ventana de {b.window_hours} h)")
    out.append(f"SEMÁFORO GLOBAL: {b.overall.label}")
    c = b.counts
    out.append(f"  NOTAMs: {b.notam_level.label} — {c[Level.RED]} rojo, {c[Level.AMBER]} ámbar, "
               f"{c[Level.GREEN]} verde"
               + (f" (de los verdes, {b.needs_review} sin regla: leer)" if b.needs_review else ""))
    if b.weather_level is not None:
        out.append(f"  Clima:  {b.weather_level.label} — {'; '.join(b.weather_reasons)}")
    elif b.weather is not None:
        out.append(f"  Clima:  no evaluado — {'; '.join(b.weather_reasons)}")
    else:
        out.append("  Clima:  no consultado (usa --weather)")
    out.append(f"  Excluidos: {b.expired} vencidos, {b.beyond_window} que inician después de la ventana")
    if b.needs_review:
        out.append("  Nota: los NOTAMs 'sin regla' no se dan por seguros; léelos en su sección.")
    out.append("")

    if b.weather is not None:
        out += _weather_block(b)

    for level in (Level.RED, Level.AMBER):
        items = [i for i in b.items if i.level == level]
        if items:
            out.append(f"== {level.label} ({len(items)}) ==")
            shown = items if verbose else items[:MAX_DETAIL]
            for i in shown:
                out += _item_block(i, show_icao)
            if len(items) > len(shown):
                out.append(f"  ... {len(items) - len(shown)} más, en una línea (--verbose para el detalle):")
                out += [f"  - {i.notam.number:<12} {i.decoded.summary_es}" for i in items[len(shown):]]
            out.append("")

    review = [i for i in b.items if i.decoded.needs_review]
    if review:
        out.append(f"== REQUIEREN LECTURA ({len(review)}) — sin regla que los clasifique ==")
        for i in review:
            out += _item_block(i, show_icao)
        out.append("")

    green = [i for i in b.items if i.level == Level.GREEN and not i.decoded.needs_review]
    if green:
        out.append(f"== VERDE ({len(green)}) — informativos o sin impacto evidente ==")
        if verbose:
            for i in green:
                out.append(f"  - {i.notam.number:<12} {i.decoded.summary_es}")
        else:
            by_cat = Counter(q.CATEGORY_ES.get(i.decoded.category, i.decoded.category) for i in green)
            out.append("  " + " · ".join(f"{name}: {n}" for name, n in by_cat.most_common()))
            out.append("  (usa --verbose para listarlos)")
        out.append("")

    if not b.items:
        out.append("Sin NOTAMs relevantes en la ventana.")
    out.append("Aviso: apoyo informativo; no sustituye el briefing oficial (14 CFR 91.103).")
    return "\n".join(out)


def _weather_block(b: Briefing) -> list[str]:
    wx = b.weather
    lines = [f"== Clima {wx.station} =="]
    if wx.metar:
        lines.append(f"  METAR ({wx.metar.flight_category or '?'}): {wx.metar.raw}")
    if wx.taf:
        lines.append(f"  TAF: {wx.taf.raw}")
    lines += [f"  aviso: {e}" for e in wx.errors]
    lines.append("")
    return lines


def _item_block(i: AssessedNotam, show_icao: bool) -> list[str]:
    d, n = i.decoded, i.notam
    when = f"{_dt(n.start_utc, '?')} a {_dt(n.end_utc)}"
    tag = f"[{i.level.label}]" if not d.needs_review else "[LEER]"
    lines = [f"{tag} {n.number} · {d.summary_es}"]
    lines.append(f"    Vigencia: {when}" + ("  (aún no inicia)" if i.upcoming else ""))
    if d.schedule:
        lines.append(f"    Horario (línea D, no evaluado): {d.schedule}")
    if d.lower_limit or d.upper_limit:
        lines.append(f"    Altitudes: {d.lower_limit or '?'} a {d.upper_limit or '?'}")
    lines.append(f"    Motivo: {i.reason}")
    lines.append(f"    Cómo se decodificó: {d.evidence}")
    lines.append(f"    Texto: {d.body}")
    if show_icao and n.icao_text:
        lines.append("    ICAO:")
        lines += ["      " + ln for ln in n.icao_text.splitlines()]
    return lines
