"""Semáforo de riesgo por reglas (determinista): NOTAM por NOTAM, clima y briefing completo.

Cada decisión lleva su *motivo* en texto, para poder explicarla y defenderla. Los umbrales de
viento y visibilidad son didácticos, NO criterios operativos: un despachador aplica los
mínimos de su operador, de la aeronave y del procedimiento.

Principio: ante la duda, no bajar el riesgo. Un cierre ROJO solo se rebaja si el código Q
dice otra cosa; un texto libre sin regla no se da por seguro: queda `needs_review` y se
cuenta aparte en el resumen.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import IntEnum

from . import qcode as q
from .decoder import DecodedNotam, decode
from .models import Notam
from .weather import Metar, Weather

DEFAULT_WINDOW_HOURS = 24
METAR_STALE_HOURS = 2
WIND_CAUTION_KT, WIND_CRITICAL_KT = 25, 35


# Orden operativo dentro de un mismo nivel: lo que más pesa en un despacho va primero.
CATEGORY_PRIORITY = [q.AERODROME, q.RUNWAY, q.APPROACH, q.NAVAID, q.ATC, q.RESTRICTION, q.WARNING,
                     q.AIRSPACE, q.COMM, q.TAXIWAY, q.SERVICES, q.LIGHTING, q.OBSTACLE, q.INFO]


def _priority(category: str) -> int:
    return CATEGORY_PRIORITY.index(category) if category in CATEGORY_PRIORITY else len(CATEGORY_PRIORITY)


class Level(IntEnum):
    GREEN = 0   # sin impacto operacional evidente / informativo
    AMBER = 1   # atención: afecta procedimientos, ayudas, rodaje o espacio aéreo
    RED = 2     # cierre de aeródromo o pista, o clima por debajo de mínimos IFR bajos

    @property
    def label(self) -> str:
        return {Level.GREEN: "VERDE", Level.AMBER: "ÁMBAR", Level.RED: "ROJO"}[self]


def classify(d: DecodedNotam) -> tuple[Level, str]:
    """Nivel y motivo de un NOTAM ya decodificado."""
    cat, kind = d.category, d.kind

    if kind in (q.RESTORED, q.CANCELLED, q.OK, q.INFORMATIONAL) or cat == q.INFO:
        return Level.GREEN, "sin impacto: se restableció, canceló o es informativo"
    if d.unlit:
        return Level.AMBER, "obstáculo sin iluminar según el texto"
    if kind == q.OUT:
        if d.confirmed_closure:
            extra = " (posible cierre parcial: leer el texto)" if d.partial_hint else ""
            return Level.RED, f"cierre de {'pista' if cat == q.RUNWAY or d.subject_code == 'MR' else 'aeródromo'}{extra}"
        return Level.AMBER, f"{d.subject_es}: no disponible o fuera de servicio"
    if kind in (q.LIMITED, q.HAZARD):
        return Level.AMBER, "limitación o peligro operacional"
    if kind == q.ACTIVE:
        return Level.AMBER, "actividad que afecta a la operación o al espacio aéreo"
    if kind == q.CHANGE:
        if cat in (q.RUNWAY, q.APPROACH):
            return Level.AMBER, "cambio en pista o en procedimiento (distancias, mínimos, rutas)"
        return Level.GREEN, "cambio sin degradación evidente"
    # PLAIN: no hay regla. No se baja el riesgo en silencio: se avisa.
    return Level.GREEN, "texto libre sin regla aplicable; requiere lectura"


def assess_weather(wx: Weather, now: datetime | None = None) -> tuple[Level | None, list[str]]:
    """Nivel y motivos a partir del METAR. Sin METAR devuelve nivel None (no evaluado), nunca VERDE."""
    now = now or datetime.now(timezone.utc)
    m: Metar | None = wx.metar
    if m is None:
        return None, ["sin METAR: clima no evaluado"]
    level, reasons = Level.GREEN, []

    def raise_to(new: Level, why: str) -> None:
        nonlocal level
        level = max(level, new)
        reasons.append(why)

    cat = (m.flight_category or "").upper()
    if cat == "LIFR":
        raise_to(Level.RED, "categoría de vuelo LIFR (techo/visibilidad muy bajos)")
    elif cat == "IFR":
        raise_to(Level.AMBER, "categoría de vuelo IFR")
    for code, why, lvl in (("FC", "nube embudo/tornado", Level.RED), ("VA", "ceniza volcánica", Level.RED),
                           ("TS", "tormenta", Level.AMBER), ("GR", "granizo", Level.AMBER),
                           ("FZ", "precipitación o niebla engelante", Level.AMBER)):
        if code in (m.wx or ""):
            raise_to(lvl, why)
    wind = max(m.wind_kt or 0, m.gust_kt or 0)
    if wind >= WIND_CRITICAL_KT:
        raise_to(Level.RED, f"viento/ráfaga de {wind} kt")
    elif wind >= WIND_CAUTION_KT:
        raise_to(Level.AMBER, f"viento/ráfaga de {wind} kt")
    if m.observed_utc and now - m.observed_utc > timedelta(hours=METAR_STALE_HOURS):
        hours = (now - m.observed_utc).total_seconds() / 3600
        raise_to(Level.AMBER, f"METAR desactualizado ({hours:.0f} h)")
    if not reasons:
        reasons.append(f"condiciones {cat or 'sin categoría'} sin fenómenos significativos")
    return level, reasons


@dataclass(frozen=True)
class AssessedNotam:
    notam: Notam
    decoded: DecodedNotam
    level: Level
    reason: str
    upcoming: bool  # todavía no inicia (empieza dentro de la ventana)

    def to_dict(self) -> dict:
        d = self.notam.to_dict()
        d["decoded"] = self.decoded.to_dict()
        d["level"] = self.level.label
        d["level_reason"] = self.reason
        d["upcoming"] = self.upcoming
        return d


@dataclass(frozen=True)
class Briefing:
    icao: str
    generated_utc: datetime
    window_hours: int
    items: list[AssessedNotam]          # relevantes en la ventana, de mayor a menor riesgo
    expired: int                        # ya vencidos (excluidos)
    beyond_window: int                  # empiezan después de la ventana (excluidos)
    weather: Weather | None = None
    weather_level: Level | None = None  # None = clima no evaluado
    weather_reasons: list[str] = field(default_factory=list)

    @property
    def notam_level(self) -> Level:
        return max((i.level for i in self.items), default=Level.GREEN)

    @property
    def overall(self) -> Level:
        return max(self.notam_level, self.weather_level or Level.GREEN)

    @property
    def counts(self) -> dict[Level, int]:
        return {lvl: sum(1 for i in self.items if i.level == lvl) for lvl in (Level.RED, Level.AMBER, Level.GREEN)}

    @property
    def needs_review(self) -> int:
        return sum(1 for i in self.items if i.decoded.needs_review)

    def to_dict(self) -> dict:
        out = {
            "icao": self.icao,
            "generated_utc": self.generated_utc.isoformat(),
            "window_hours": self.window_hours,
            "overall": self.overall.label,
            "notam_level": self.notam_level.label,
            "counts": {lvl.label: n for lvl, n in self.counts.items()},
            "needs_review": self.needs_review,
            "excluded": {"expired": self.expired, "beyond_window": self.beyond_window},
            "notams": [i.to_dict() for i in self.items],
        }
        if self.weather is not None:
            out["weather"] = self.weather.to_dict()
            out["weather_level"] = self.weather_level.label if self.weather_level is not None else None
            out["weather_reasons"] = self.weather_reasons
        return out


def build_briefing(icao: str, notams: list[Notam], weather: Weather | None = None,
                   now: datetime | None = None, window_hours: int = DEFAULT_WINDOW_HOURS) -> Briefing:
    """Filtra los NOTAMs relevantes para [now, now+ventana], los clasifica y los ordena.

    Relevante = ya vigente o que empieza dentro de la ventana, y que no venció. El horario de la
    línea D (p. ej. "MON TUE 0330-2200") NO se evalúa: un NOTAM con horario cuenta como vigente
    todo el rango y se muestra su horario para que lo lea una persona.
    """
    now = now or datetime.now(timezone.utc)
    horizon = now + timedelta(hours=window_hours)
    items: list[AssessedNotam] = []
    expired = beyond = 0
    for n in notams:
        if n.end_utc is not None and n.end_utc < now:
            expired += 1
            continue
        if n.start_utc is not None and n.start_utc > horizon:
            beyond += 1
            continue
        d = decode(n)
        level, reason = classify(d)
        items.append(AssessedNotam(n, d, level, reason, upcoming=bool(n.start_utc and n.start_utc > now)))
    items.sort(key=lambda i: (-i.level, _priority(i.decoded.category)))  # estable: respeta el orden de FNS

    wl, wr = (assess_weather(weather, now) if weather is not None else (None, []))
    return Briefing(icao, now, window_hours, items, expired, beyond, weather, wl, wr)
