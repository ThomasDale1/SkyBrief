"""Modelo de datos de SkyBrief."""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from datetime import datetime, timezone

_FNS_DATE = re.compile(r"^(\d{2})/(\d{2})/(\d{4}) (\d{2})(\d{2})")


def parse_fns_datetime(raw: str) -> datetime | None:
    """Convierte '12/16/2026 1915' (UTC, formato FNS) a datetime con tz UTC.

    Devuelve None si la fecha no es concreta: 'PERM' (permanente) o vacía.
    Sufijos como 'EST' (fin estimado) se ignoran; la hora sigue siendo la estimada.
    """
    raw = (raw or "").strip()
    m = _FNS_DATE.match(raw)
    if not m:
        return None
    month, day, year, hour, minute = (int(g) for g in m.groups())
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


@dataclass(frozen=True)
class Notam:
    location: str
    number: str
    notam_class: str
    start_utc: datetime | None
    end_utc: datetime | None  # None = permanente o sin fecha concreta
    text: str
    icao_text: str = ""  # mensaje ICAO completo (línea Q, A, B, C, E...); vacío si FNS no lo trae

    def is_active(self, now: datetime | None = None) -> bool:
        now = now or datetime.now(timezone.utc)
        if self.start_utc and self.start_utc > now:
            return False
        return self.end_utc is None or self.end_utc >= now

    def to_dict(self) -> dict:
        d = asdict(self)
        d["start_utc"] = self.start_utc.isoformat() if self.start_utc else None
        d["end_utc"] = self.end_utc.isoformat() if self.end_utc else None
        return d
