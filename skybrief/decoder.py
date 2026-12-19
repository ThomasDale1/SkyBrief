"""Decodificador por reglas de NOTAMs (sin LLM, determinista y sin red).

Entrada: un `Notam` (models.py). Salida: un `DecodedNotam` con
  - los campos del mensaje ICAO (línea Q con FIR, código, alcance, límites, coordenadas; A..G),
  - el significado en español del código Q (tema + condición),
  - la categoría y el tipo de condición con los que risk.py decide el semáforo.

Dos fuentes de significado, en este orden:
1. Código Q (`QMRLC` = pista + cerrada). Es lo más fiable.
2. Texto libre. Se usa cuando no hay línea Q (NOTAMs FDC/LTA de EE. UU. vienen sin mensaje ICAO)
   o cuando el código termina en `XX` ("condición en lenguaje claro"). Aquí se buscan palabras
   clave (CLSD, U/S...). Es más débil, y por eso queda anotado en `evidence`.

Si ninguna fuente da significado, `kind == PLAIN` y el NOTAM se marca `needs_review`
(candidato natural para el LLM del Día 4).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict

from . import qcode as q
from .models import Notam

_HEADER = re.compile(r"^\s*(\S+)\s+NOTAM([NRC])\b(?:[ \t]+([A-Z]?\d{1,5}/\d{2,4})\b)?", re.I)
_ITEM = re.compile(r"(?<![A-Z0-9])([QABCDEFG])\)\s*")
_ITEM_ORDER = "QABCDEFG"
_QLINE_COORD = re.compile(r"^(\d{2})(\d{2})([NS])(\d{3})(\d{2})([EW])(\d{3})?$")

_RUNWAY = re.compile(r"\bRWY\s+(\d{2}[LRC]?(?:/\d{2}[LRC]?)?)\b")
_TAXIWAY = re.compile(r"\bTWY\s+([A-Z]{1,2}\d{0,2})\b")
_NOT_TAXIWAY_ID = {"IN", "AT", "TO", "BY", "OF", "ON", "OR", "AS", "IS"}

# Palabras clave sobre el texto del NOTAM, por prioridad (la primera que coincide gana).
_KEYWORDS: list[tuple[str, re.Pattern]] = [
    (q.OUT, re.compile(
        r"\b(CLSD|CLOSED|U/S|UNSERVICEABLE|OUT OF SERVICE|NOT AVBL|UNAVBL|NOT AVAILABLE|"
        r"NOT AUTHORI[SZ]ED|NOT USABLE|UNUSABLE|DECOMMISSIONED|INOP|PROCEDURE NA|N/A)\b")),
    (q.HAZARD, re.compile(
        r"\b(WIP|WORK IN PROGRESS|CONSTRUCTION|BIRDS?|WILDLIFE|BRAKING ACTION|SNOW|ICE|SLUSH|"
        r"STANDING WATER|FOD|VOLCANIC|LASER|UNMANNED|MAINT|MAINTENANCE)\b")),
    (q.LIMITED, re.compile(
        r"\b(RESTRICTED|LIMITED|REDUCED|PROHIBITED|DOWNGRADED|PPR|PERMISSION|MISSING|OBSC|FADED|"
        r"NOT STD|NOT STANDARD|DAMAGED|DEFECTIVE|UNREADABLE)\b")),
]
_KEYWORD_KIND_ES = {
    q.OUT: "fuera de servicio o cerrado (según el texto)",
    q.HAZARD: "peligro operacional (según el texto)",
    q.LIMITED: "con limitaciones (según el texto)",
}
_OUT_WORD_ES = {
    "CLSD": "cerrado", "CLOSED": "cerrado", "U/S": "fuera de servicio", "UNSERVICEABLE": "fuera de servicio",
    "OUT OF SERVICE": "fuera de servicio", "INOP": "fuera de servicio", "NOT AVBL": "no disponible",
    "UNAVBL": "no disponible", "NOT AVAILABLE": "no disponible", "NOT AUTHORIZED": "no autorizado",
    "PROCEDURE NA": "no autorizado", "N/A": "no disponible",
    "NOT AUTHORISED": "no autorizado", "NOT USABLE": "inutilizable", "UNUSABLE": "inutilizable",
    "DECOMMISSIONED": "dado de baja",
}

# Cierre inequívoco en el texto: "RWY 13/31 CLSD", "AD CLSD". Es lo único que, sin código Q
# fiable, puede dar semáforo rojo (ver risk.py).
_RUNWAY_CLOSED = re.compile(r"\bRWY\s+\d{2}[LRC]?(?:/\d{2}[LRC]?)?\s+(?:CLSD|CLOSED)\b")
_AERODROME_CLOSED = re.compile(r"\b(?:AD|AERODROME|AIRPORT|AIRFIELD)\s+(?:CLSD|CLOSED)\b")
_TRAILING_FG = re.compile(r"\s+[FG]\)\s*\S.*$")  # "... F)16000FT AMSL G)19000FT AMSL" ya va en sus campos
_PARTIAL_HINT = re.compile(r"\b(EXC|EXCEPT|BTN|BTWN|BETWEEN|PORTION|PARTIAL|PARTLY)\b")
_UNLIT = re.compile(r"\b(UNLGTD|UNLIGHTED|UNLIT|NOT LGTD|NOT LIGHTED)\b|\bLGTS?\s+(?:U/S|OTS|INOP)\b")

# Sin línea Q: tema por palabras del texto, en orden de prioridad (más específico primero).
_TEXT_SUBJECTS: list[tuple[re.Pattern, str, str]] = [
    (re.compile(r"\b(OBST|CRANE|TOWER|ANTENNA|MAST|STACK)\b"), "Obstáculo", q.OBSTACLE),
    (re.compile(r"^(IAP|SID|STAR|ODP|DP)\b"), "Procedimiento de aproximación/salida", q.APPROACH),
    (re.compile(r"\b(ALS|PAPI|VASI|REIL|MALSR|RCLL|RLLS|RAIL|HIRL|MIRL|ODALS|LGTS?|LIGHTS?|LIGHTING|BEACON)\b"), "Iluminación", q.LIGHTING),
    (re.compile(r"\b(RNAV|RNP|APPROACH(ES)?|INSTRUMENT APPROACH|DEPARTURE PROCEDURE)\b"),
     "Procedimiento de aproximación/salida", q.APPROACH),
    (re.compile(r"\b(ILS|LOC|LOCALIZER|GLIDE ?SLOPE|GS|VOR|NDB|DME|TACAN|VORTAC|NAV)\b"), "Radioayuda", q.NAVAID),
    (re.compile(r"\bTWY\b|\bTAXIWAY\b"), "Calle de rodaje", q.TAXIWAY),
    (re.compile(r"\b(APRON|RAMP|STAND|GATE|PARKING)\b"), "Plataforma", q.TAXIWAY),
    (re.compile(r"\bRWY\b|\bRUNWAY\b"), "Pista", q.RUNWAY),
    (re.compile(r"\b(AD|AERODROME|AIRPORT|AIRFIELD)\b"), "Aeródromo", q.AERODROME),
    (re.compile(r"\b(ATIS|TWR|TOWER|APP|ATC|CLNC|CLEARANCE|FREQ)\b"), "Servicio ATS", q.ATC),
    (re.compile(r"^COM\b"), "Comunicaciones", q.COMM),
    (re.compile(r"\b(FUEL|FIRE|ARFF|RFF)\b"), "Servicio de aeródromo", q.SERVICES),
    (re.compile(r"\b(AIRSPACE|TFR|MOA|PROHIBITED AREA|RESTRICTED AREA|DANGER AREA)\b"),
     "Espacio aéreo restringido", q.RESTRICTION),
]


@dataclass(frozen=True)
class DecodedNotam:
    number: str
    message_type: str          # N nuevo, R reemplaza, C cancela; "" si no hay mensaje ICAO
    references: str            # número que reemplaza/cancela (R/C)
    has_icao: bool
    qcode: str                 # "QMRLC" o ""
    subject_code: str          # "MR" ("" si el tema se dedujo del texto)
    subject_es: str
    category: str              # ver qcode.CATEGORY_ES; "unknown" si no hay forma de saberlo
    condition_code: str        # "LC"
    condition_es: str
    kind: str                  # tipo de condición (qcode.OUT, HAZARD...)
    source: str                # "qcode" | "text" | "none"
    evidence: str              # explicación legible de cómo se llegó a categoría y tipo
    confirmed_closure: bool    # cierre de aeródromo/pista respaldado por código Q o texto inequívoco
    partial_hint: bool         # el texto sugiere cierre parcial (EXC, BTN...): revisar
    unlit: bool                # obstáculo sin iluminar según el texto
    needs_review: bool         # sin regla que lo explique: leer el texto (o pasarlo al LLM)
    fir: str
    traffic: str               # I (IFR), V (VFR), IV
    purpose: str
    scope: str                 # A aeródromo, E en ruta, W aviso, K lista de verificación
    lower_fl: int | None       # niveles de vuelo (centenas de pies); 0..999 = todos
    upper_fl: int | None
    lat: float | None
    lon: float | None
    radius_nm: int | None
    schedule: str              # línea D (horario), tal cual
    lower_limit: str           # línea F
    upper_limit: str           # línea G
    body: str                  # texto del NOTAM (línea E, o el texto de FNS si no hay mensaje ICAO)
    runways: tuple[str, ...]
    taxiways: tuple[str, ...]
    summary_es: str

    def to_dict(self) -> dict:
        d = asdict(self)
        d["runways"], d["taxiways"] = list(self.runways), list(self.taxiways)
        return d


def split_items(text: str) -> dict[str, str]:
    """Separa un mensaje ICAO en sus líneas `Q) A) B) C) D) E) F) G)`.

    Funciona con una línea por campo o con varios campos en la misma línea
    (`A)MSLP B)2611231200 C)2702231200`). Una etiqueta solo se acepta si va *después* de la
    anterior en el orden Q,A,B,C,D,E,F,G: así un "D)" dentro del texto E) no corta el texto.
    """
    found: list[tuple[str, int, int]] = []  # (letra, inicio del valor, inicio de la etiqueta)
    last = -1
    for m in _ITEM.finditer(text):
        idx = _ITEM_ORDER.index(m.group(1))
        if idx > last:
            found.append((m.group(1), m.end(), m.start()))
            last = idx
    items: dict[str, str] = {}
    for i, (letter, start, _) in enumerate(found):
        end = found[i + 1][2] if i + 1 < len(found) else len(text)
        items[letter] = " ".join(text[start:end].split())
    return items


def parse_qline(value: str) -> dict:
    """`MHCC/QPIAU/I/BO/A/000/999/1326N08903W005` -> campos. Tolera campos vacíos (`M//000//`)."""
    parts = [p.strip() for p in value.split("/")]
    parts += [""] * (8 - len(parts))
    fir, code, traffic, purpose, scope, lower, upper, geo = parts[:8]
    out = {"fir": fir, "qcode": code.upper(), "traffic": traffic, "purpose": purpose, "scope": scope,
           "lower_fl": _int_or_none(lower), "upper_fl": _int_or_none(upper),
           "lat": None, "lon": None, "radius_nm": None}
    m = _QLINE_COORD.match(geo)
    if m:
        lat = int(m[1]) + int(m[2]) / 60
        lon = int(m[4]) + int(m[5]) / 60
        out["lat"] = round(-lat if m[3] == "S" else lat, 4)
        out["lon"] = round(-lon if m[6] == "W" else lon, 4)
        out["radius_nm"] = int(m[7]) if m[7] else None
    return out


def _int_or_none(s: str) -> int | None:
    return int(s) if s.isdigit() else None


def _unique(matches: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(matches))


def _keyword_kind(text: str) -> tuple[str, str] | None:
    for kind, pattern in _KEYWORDS:
        m = pattern.search(text)
        if m:
            return kind, m.group(0)
    return None


def _subject_from_text(text: str) -> tuple[str, str] | None:
    for pattern, desc, category in _TEXT_SUBJECTS:
        if pattern.search(text):
            return desc, category
    return None


def decode(notam: Notam) -> DecodedNotam:
    """Decodifica un NOTAM. Nunca lanza: lo que no se entiende queda como `needs_review`."""
    items: dict[str, str] = {}
    header = _HEADER.match(notam.icao_text) if notam.icao_text else None
    if notam.icao_text:
        items = split_items(notam.icao_text)
    qline = parse_qline(items["Q"]) if "Q" in items else {}

    # Se muestra el texto tradicional de FNS (`notam.text`): la línea E del mensaje ICAO a veces
    # llega corrupta (p. ej. "CLSDTWY ARSTRCTN>0? TO|"). Para decodificar se usan ambas.
    body = notam.text or items.get("E", "")
    body_u = f"{notam.text} {items.get('E', '')}".upper()
    if "F" in items or "G" in items:
        body = _TRAILING_FG.sub("", body)
    qc = qline.get("qcode", "")

    subject_code = cond_code = ""
    subject_es, category = "", "unknown"
    condition_es, kind, source = "", q.PLAIN, "none"
    evidence_parts: list[str] = []

    if qc and not (len(qc) == 5 and qc[0] == "Q"):
        evidence_parts.append(f"código Q no reconocido: {qc}")
    if len(qc) == 5 and qc[0] == "Q":
        subject_code, cond_code = qc[1:3], qc[3:5]
        if subject_code in q.SUBJECTS:
            subject_es, category = q.SUBJECTS[subject_code]
            source = "qcode"
            evidence_parts.append(f"Q {qc}: {subject_code} = {subject_es}")
        else:
            evidence_parts.append(f"Q {qc}: tema {subject_code} desconocido")
        if cond_code in q.CONDITIONS:
            condition_es, kind = q.CONDITIONS[cond_code]
            evidence_parts.append(f"{cond_code} = {condition_es}")
        else:
            evidence_parts.append(f"condición {cond_code} desconocida")
            kind = q.PLAIN

    # Respaldo por texto: sin tema, o con condición XX / desconocida.
    if category == "unknown":
        guess = _subject_from_text(body_u)
        if guess:
            subject_es, category = guess
            source = source if source != "none" else "text"
            evidence_parts.append(f"tema por texto: {subject_es}")
    if kind == q.PLAIN:
        hit = _keyword_kind(body_u)
        if hit:
            kind, word = hit
            condition_es = (_OUT_WORD_ES.get(word, "") + " (según el texto)").strip() \
                if kind == q.OUT and word in _OUT_WORD_ES else _KEYWORD_KIND_ES[kind]
            source = "qcode" if source == "qcode" else "text"
            evidence_parts.append(f"condición por texto: '{word}'")
        elif source == "qcode" and category == q.APPROACH:
            kind, condition_es = q.CHANGE, "procedimiento modificado (ver texto)"
        elif category == q.OBSTACLE:
            kind, condition_es = q.CHANGE, "obstáculo reportado"
    closure_in_text = bool(_RUNWAY_CLOSED.search(body_u) or _AERODROME_CLOSED.search(body_u))
    qcoded_closure = source == "qcode" and subject_code in ("FA", "MR") and cond_code not in ("XX", "") \
        and kind == q.OUT
    confirmed = (kind == q.OUT) and (qcoded_closure or (closure_in_text and category in (q.RUNWAY, q.AERODROME)))
    if confirmed and closure_in_text and not qcoded_closure:
        evidence_parts.append("cierre explícito en el texto")

    needs_review = kind == q.PLAIN
    if needs_review:
        evidence_parts.append("sin regla aplicable: leer el texto")
        condition_es = condition_es or "ver texto"

    runways = _unique(_RUNWAY.findall(body_u))
    taxiways = _unique([t for t in _TAXIWAY.findall(body_u) if t not in _NOT_TAXIWAY_ID])

    return DecodedNotam(
        number=notam.number,
        message_type=(header.group(2).upper() if header else ""),
        references=((header.group(3) or "") if header and header.group(2).upper() in "RC" else ""),
        has_icao=bool(items),
        qcode=qc, subject_code=subject_code, subject_es=subject_es or "Sin clasificar", category=category,
        condition_code=cond_code, condition_es=condition_es, kind=kind, source=source,
        evidence="; ".join(evidence_parts) or "sin información para clasificar",
        confirmed_closure=confirmed,
        partial_hint=confirmed and bool(_PARTIAL_HINT.search(body_u)),
        unlit=category == q.OBSTACLE and bool(_UNLIT.search(body_u)),
        needs_review=needs_review,
        fir=qline.get("fir", ""), traffic=qline.get("traffic", ""), purpose=qline.get("purpose", ""),
        scope=qline.get("scope", ""), lower_fl=qline.get("lower_fl"), upper_fl=qline.get("upper_fl"),
        lat=qline.get("lat"), lon=qline.get("lon"), radius_nm=qline.get("radius_nm"),
        schedule=items.get("D", ""), lower_limit=items.get("F", ""), upper_limit=items.get("G", ""),
        body=" ".join(body.split()),
        runways=runways, taxiways=taxiways,
        summary_es=_summary(subject_es or "Sin clasificar", condition_es, runways, taxiways),
    )


def _summary(subject: str, condition: str, runways: tuple[str, ...], taxiways: tuple[str, ...]) -> str:
    where = []
    if runways:
        where.append("pista " + ", ".join(runways))
    if taxiways:
        where.append("calle " + ", ".join(taxiways))
    place = f" ({'; '.join(where)})" if where else ""
    return f"{subject}{place}: {condition}" if condition else f"{subject}{place}"
