"""Reconcile XBRL values against PDF values. PDF wins on any disagreement."""
from __future__ import annotations

import math

SCALE_NAMES = {1e2: "100 (lakh<->crore or % mix-up)", 1e3: "thousand", 1e5: "lakh",
               1e6: "million", 1e7: "crore", 1e9: "billion", 10: "10 (lakh<->million)"}


def _scale_error(xv: float, pv: float) -> str | None:
    if not xv or not pv:
        return None
    ratio = xv / pv
    for factor, name in SCALE_NAMES.items():
        for r, direction in ((factor, "XBRL too large"), (1 / factor, "XBRL too small")):
            if math.isclose(ratio, r, rel_tol=0.02):
                return f"{direction} by {name} (x{factor:g})"
    return None


def tolerance(p: dict) -> float:
    # half of the last printed digit in the PDF, in base units, or 0.5% whichever larger
    rounding = 0.5 * (10 ** -p.get("decimals", 0)) * p.get("scale", 1.0)
    return max(rounding, abs(p["value"]) * 0.005) * (1 + 1e-9) + 1e-9


def reconcile(xbrl: dict, pdf: dict, keys) -> list[dict]:
    rows = []
    for key in keys:
        x, p = xbrl.get(key), pdf.get(key)
        xv = x.as_float() if x is not None else None
        pv = p["value"] if p else None
        rec = {
            "row": key[0], "gender": key[1], "measure": key[2],
            "xbrl_value": xv, "xbrl_concept": x.concept if x is not None else None,
            "xbrl_context": x.context_id if x is not None else None,
            "pdf_value": pv, "pdf_raw": p["raw"] if p else None, "pdf_page": p["page"] if p else None,
        }
        if xv is None and pv is None:
            status, note, final = "MISSING_BOTH", "", None
        elif pv is None and xv == 0:
            status, note, final = "NOT_REPORTED", "row absent in PDF; XBRL is 0", 0.0
        elif pv is None:
            status, note, final = "PDF_NOT_FOUND", "review manually; using XBRL", xv
        elif xv is None:
            status, note, final = "XBRL_MISSING", "", pv
        elif abs(xv - pv) <= tolerance(p):
            status, note, final = "MATCH", "", xv
        elif key[2] == "Percent" and xv <= 1 and abs(xv * 100 - pv) <= tolerance(p):
            status, note, final = "MATCH", "XBRL stores fraction; converted to %", pv
        else:
            se = _scale_error(xv, pv)
            status = "SCALE_ERROR" if se else "MISMATCH"
            note, final = se or f"diff={xv - pv:,.2f}", pv
        rec.update(status=status, note=note, final_value=final)
        rows.append(rec)
    return rows
