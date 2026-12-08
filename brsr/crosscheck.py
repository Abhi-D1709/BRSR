"""Cross-check: P5 EI-2 (minimum wages) Total column vs Section A Q20 headcounts.

The minimum-wage table's Total (A) for the current FY should equal Q20's figure for the same group and gender
(Permanent / Other than permanent employees and workers; Male, Female, sub-total); Total (D) for the previous FY
should equal Q20 of the previous year's filing. Differences can be genuine (scope, cut-off date), so they are
flagged for review, not corrected."""

GROUPS = [f"{p}_{k}" for p in ("Emp", "Wrk") for k in ("Permanent", "OtherThanPermanent")]
Q20_COL = {"All": "Total", "Male": "Male/Number", "Female": "Female/Number"}


def _prev(fy: str) -> str:
    a = int(fy[:4]) - 1
    return f"{a}-{str(a + 1)[2:]}"


def compare(rows: list[dict]) -> list[dict]:
    """rows: published value rows (fy, symbol, section, row, col, final_value, status). One output row per
    company-year, minimum-wage row and period."""
    num = lambda x: float(x) if x not in (None, "") else None
    q20, mw = {}, {}
    for r in rows:
        if r["section"] == "workforce" and r["row"] in GROUPS and r["col"] in Q20_COL.values():
            q20[(r["fy"], r["symbol"], r["row"], r["col"])] = (num(r["final_value"]), r["status"])
        elif r["section"] == "minwage" and r["col"] in ("CY/Total", "PY/Total"):
            mw[(r["fy"], r["symbol"], r["row"], r["col"][:2])] = (num(r["final_value"]), r["status"])
    out = []
    for (fy, sym, row, per), (mv, ms) in sorted(mw.items()):
        grp, g = row.rsplit("_", 1)
        qfy = fy if per == "CY" else _prev(fy)
        qv, qs = q20.get((qfy, sym, grp, Q20_COL[g]), (None, ""))
        if mv is None or qv is None:
            res = "Q20 not available" if qv is None and mv is not None else "No minimum-wage figure"
        elif ms == "NOT_REPORTED" and not mv and qv:
            res = "Not reported in min-wage table"
        elif mv == qv:
            res = "Match"
        else:
            res = "Differs"
        out.append({"fy": fy, "symbol": sym, "row": row, "period": "Current FY" if per == "CY" else "Previous FY",
                    "q20_fy": qfy, "minwage_total": mv, "minwage_status": ms, "q20_value": qv, "q20_status": qs,
                    "difference": (mv - qv) if mv is not None and qv is not None else None, "result": res})
    return out
