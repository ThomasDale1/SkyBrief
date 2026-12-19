import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from skybrief import qcode as q
from skybrief.decoder import decode, parse_qline, split_items
from skybrief.fns import notam_from_record
from skybrief.models import Notam

FIX = Path(__file__).parent / "fixtures"
T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)


def fixture_notam(airport: str, number: str) -> Notam:
    recs = json.loads((FIX / f"fns_{airport}.json").read_text(encoding="utf-8"))
    return notam_from_record(next(r for r in recs if r["notamNumber"] == number), airport)


def make(qcode: str = "", body: str = "", text: str = "", header: str = "A0001/26 NOTAMN") -> Notam:
    """NOTAM sintético. Sin qcode ni cuerpo => sin mensaje ICAO (como los FDC/LTA)."""
    icao = f"{header}\nQ) MHCC/{qcode}/IV/BO/A/000/999/1326N08903W005\nA) MSLP\nE) {body}" if qcode else ""
    return Notam("MSLP", "A0001/26", "", T0, None, text or body, icao)


# --- partición del mensaje y línea Q -------------------------------------------------------

def test_split_items_one_field_per_line_and_inline():
    msg = "A2182/26 NOTAMN\nQ)MHCC/QWULW/IV/BO/AW/160/190/1326N08903W005\nA)MSLP B)2610190330 C)2701182200\nD)MON TUE 0330-2200\nE)UNMANNED AIRCRAFT\nF)16000FT AMSL G)19000FT AMSL"
    it = split_items(msg)
    assert it["A"] == "MSLP" and it["B"] == "2610190330" and it["C"] == "2701182200"
    assert it["D"] == "MON TUE 0330-2200" and it["E"] == "UNMANNED AIRCRAFT"
    assert it["F"] == "16000FT AMSL" and it["G"] == "19000FT AMSL"


def test_split_items_does_not_cut_text_on_parenthesis_inside_e():
    msg = "X NOTAMN\nQ) A/QOBXX/IV/M//000//4038N07346W005\nA) KJFK\nB) 2607141818\nC) 2801252359\nE) CRANE (ASN 2023-AEA-2063-NRA) 403855N0734643W 261FT (250FT AGL) FLAGGED AND LGTD"
    e = split_items(msg)["E"]
    assert e.startswith("CRANE (ASN 2023-AEA-2063-NRA)") and e.endswith("FLAGGED AND LGTD")


def test_split_items_label_out_of_order_is_text():
    # un "D)" después de E) no es la línea D: va en el texto
    it = split_items("Q) A/QMXLC/IV/M/A/000/999/0000N00000E005\nA) X\nE) CLSD AT GATE D) AND E) NEXT")
    assert "D" not in it and "D) AND" in it["E"]


def test_parse_qline_full():
    p = parse_qline("MHCC/QPIAU/I/BO/A/000/999/1326N08903W005")
    assert (p["fir"], p["qcode"], p["traffic"], p["purpose"], p["scope"]) == ("MHCC", "QPIAU", "I", "BO", "A")
    assert (p["lower_fl"], p["upper_fl"], p["radius_nm"]) == (0, 999, 5)
    assert p["lat"] == pytest.approx(13.4333, abs=1e-3) and p["lon"] == pytest.approx(-89.05, abs=1e-3)


def test_parse_qline_empty_fields_and_southern_hemisphere():
    p = parse_qline("KZNY/QOBXX/IV/M//000//4038N07346W005")
    assert p["scope"] == "" and p["lower_fl"] == 0 and p["upper_fl"] is None and p["radius_nm"] == 5
    s = parse_qline("SCEL/QMRLC/IV/NBO/A/000/999/3323S07044W005")
    assert s["lat"] < 0 and s["lon"] < 0


def test_parse_qline_garbage_does_not_crash():
    p = parse_qline("???")
    assert p["qcode"] == "" and p["lat"] is None


# --- decodificación de NOTAMs reales (fixtures) ---------------------------------------------

def test_real_approach_not_available():
    d = decode(fixture_notam("MSLP", "V0330/26"))
    assert (d.qcode, d.subject_code, d.condition_code) == ("QPIAU", "PI", "AU")
    assert (d.category, d.kind, d.source) == (q.APPROACH, q.OUT, "qcode")
    assert d.fir == "MHCC" and d.runways == ("07",)
    assert not d.confirmed_closure and not d.needs_review
    assert d.message_type == "N"


def test_real_taxiway_closed_uses_clean_text_not_corrupt_icao_line():
    n = fixture_notam("KJFK", "02/434")
    assert "CLSDTWY" in n.icao_text  # la línea E de FNS llega corrupta...
    d = decode(n)
    assert (d.category, d.kind) == (q.TAXIWAY, q.OUT)
    assert d.body == n.text and "CLSDTWY" not in d.body  # ...y se muestra el texto tradicional
    assert d.taxiways == ("VA", "A")


def test_real_ils_marker_out_of_service():
    d = decode(fixture_notam("KJFK", "08/461"))
    assert (d.subject_code, d.condition_code, d.category, d.kind) == ("II", "AS", q.NAVAID, q.OUT)
    assert d.runways == ("04R",)


def test_real_crane_without_q_line_is_obstacle_not_review():
    d = decode(fixture_notam("KJFK", "12/029"))
    assert not d.has_icao and d.source == "text"
    assert (d.category, d.kind) == (q.OBSTACLE, q.CHANGE) and not d.needs_review and not d.unlit


def test_real_text_only_light_out_of_service():
    d = decode(fixture_notam("KJFK", "10/261"))
    assert (d.category, d.kind, d.source) == (q.LIGHTING, q.OUT, "text")
    assert "U/S" in d.evidence and d.qcode == ""


def test_real_lta_without_icao_needs_review():
    d = decode(fixture_notam("KJFK", "LTA-N90-129"))
    assert d.category == q.APPROACH and d.kind == q.PLAIN and d.needs_review


def test_real_replacement_notam_type():
    assert decode(fixture_notam("KJFK", "07/189")).message_type == "R"


def test_trigger_notam_is_informational():
    d = decode(fixture_notam("MSLP", "A2545/26"))
    assert d.qcode == "QFATT" and d.kind == q.INFORMATIONAL


def test_plain_condition_xx_needs_review():
    d = decode(fixture_notam("MSLP", "A2477/26"))
    assert d.qcode == "QSPXX" and d.kind == q.PLAIN and d.needs_review


# --- cierres: qué cuenta como confirmado -----------------------------------------------------

def test_qcode_runway_closed_is_confirmed():
    d = decode(make("QMRLC", "RWY 13/31 CLSD"))
    assert d.confirmed_closure and not d.partial_hint


def test_qcode_aerodrome_closed_is_confirmed():
    assert decode(make("QFALC", "AD CLSD")).confirmed_closure


def test_xx_runway_with_explicit_text_closure_is_confirmed():
    assert decode(make("QMRXX", "RWY 13/31 CLSD")).confirmed_closure


def test_xx_runway_with_other_unserviceable_item_is_not_a_closure():
    d = decode(make("QMRXX", "RWY 13 PAPI U/S"))
    assert d.kind == q.OUT and not d.confirmed_closure


def test_closure_with_exception_gets_partial_hint_but_stays_confirmed():
    d = decode(make("QMRLC", "RWY 13/31 CLSD EXC FOR EMERGENCY"))
    assert d.confirmed_closure and d.partial_hint


def test_taxiway_closure_is_never_aerodrome_closure():
    assert not decode(make("QMXLC", "TWY A CLSD")).confirmed_closure


def test_unlit_obstacle_detected_but_flagged_and_lgtd_is_not():
    assert decode(make("QOBXX", "CRANE 200FT AGL UNLGTD")).unlit
    assert not decode(make("QOBXX", "CRANE 200FT AGL FLAGGED AND LGTD")).unlit


# --- robustez ----------------------------------------------------------------------------------

def test_unknown_qcode_does_not_crash_and_needs_review():
    d = decode(make("QZZZZ", "SOMETHING ODD"))
    assert d.category == "unknown" and d.needs_review and "desconocido" in d.evidence


def test_empty_notam_does_not_crash():
    d = decode(Notam("MSLP", "", "", None, None, "", ""))
    assert d.needs_review and d.category == "unknown" and d.summary_es


def test_notamr_reference_is_captured_only_for_replace_and_cancel():
    r = decode(make("QMXLC", "TWY A CLSD", header="A0002/26 NOTAMR A0001/26"))
    assert (r.message_type, r.references) == ("R", "A0001/26")
    n = decode(make("QMXLC", "TWY A CLSD"))
    assert n.references == ""


def test_to_dict_is_json_serializable():
    json.dumps(decode(fixture_notam("MSLP", "V0330/26")).to_dict())


def test_every_table_entry_is_well_formed():
    assert all(len(k) == 2 and k.isupper() for k in q.SUBJECTS | q.CONDITIONS)
    assert all(cat in q.CATEGORY_ES for _, cat in q.SUBJECTS.values())
    kinds = {q.OK, q.RESTORED, q.OUT, q.LIMITED, q.HAZARD, q.ACTIVE, q.CHANGE, q.CANCELLED, q.PLAIN, q.INFORMATIONAL}
    assert all(kind in kinds for _, kind in q.CONDITIONS.values())


# --- casos reales de los 156 NOTAMs de KJFK (2026-12-19) que antes se clasificaban mal --------------

def test_taxiway_sign_missing_is_taxiway_limited_not_runway_and_not_review():
    # FAA usa QMMXX para letreros y marcas de calles de rodaje (MM no es solo "marcas de pista")
    d = decode(make("QMMXX", "TWY A10 TWY DIRECTION SIGN FOR TERMINAL 4 RAMP MISSING"))
    assert (d.category, d.kind) == (q.TAXIWAY, q.LIMITED) and not d.needs_review


def test_fdc_iap_without_q_line_procedure_na_is_out():
    d = decode(Notam("KJFK", "6/3243", "", T0, None,
                     "IAP JOHN F KENNEDY INTL, NEW YORK, NY. ILS RWY 13L (CAT II) AMDT 18D ... PROCEDURE NA. "
                     "EXCEPT WHEN ADVISED BY ATCT", ""))
    assert (d.category, d.kind, d.source) == (q.APPROACH, q.OUT, "text") and "no autorizado" in d.condition_es


def test_unrecognized_qcode_text_is_reported_in_evidence_and_text_still_classifies():
    n = Notam("KJFK", "6/9505", "", T0, None, "ODP JOHN F KENNEDY INTL. TAKEOFF MINIMUMS AMDT 9A",
              "Q) KZNY/UNDEFINED/IV/NBO/A/000/999/4038N07346W005\nA) KJFK\nE) ODP TAKEOFF MINIMUMS")
    d = decode(n)
    assert "no reconocido: UNDEFINED" in d.evidence
    assert d.category == q.APPROACH and d.needs_review


def test_rlls_is_lighting_not_runway():
    d = decode(Notam("KJFK", "11/374", "", T0, None, "RWY 13L RLLS HOTEL SECTION U/S", ""))
    assert (d.category, d.kind) == (q.LIGHTING, q.OUT)


def test_altitude_lines_are_fields_not_repeated_in_the_body():
    n = fixture_notam("MSLP", "A2182/26")
    assert "F)16000FT" in n.text  # el texto de FNS las arrastra...
    d = decode(n)
    assert d.body == "UNMANNED AIRCRAFT WILL TAKE PLACE"
    assert (d.lower_limit, d.upper_limit) == ("16000FT AMSL", "19000FT AMSL")  # ...y quedan en sus campos
