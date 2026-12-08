"""Cross-check: P5 EI-1 (human rights training) Total column vs Section A Q20 headcounts.

The training table's Total (A) for the current FY should equal Q20's Total for the same row (Permanent /
Other than permanent / Total, employees and workers); Total (C) for the previous FY should equal Q20 of the
previous year's filing. Differences can be genuine (different cut-off date, scope, employees on long leave),
so they are flagged for review, not corrected."""

ROWS = [f"{p}_{k}" for p in ("Emp", "Wrk") for k in ("Permanent", "OtherThanPermanent", "Total")]


def _prev(fy: str) -> str:
    a = int(fy[:4]) - 1
    return f"{a}-{str(a + 1)[2:]}"


def compare(rows: list[dict]) -> list[dict]:
    """rows: published value rows (fy, symbol, section, row, col, final_value, status). One output row per
    company-year, training row and period."""
    num = lambda x: float(x) if x not in (None, "") else None
    q20, hr = {}, {}
    for r in rows:
        if r["section"] == "workforce" and r["col"] == "Total" and r["row"] in ROWS:
            q20[(r["fy"], r["symbol"], r["row"])] = (num(r["final_value"]), r["status"])
        elif r["section"] == "hrtraining" and r["col"] in ("CY/Total", "PY/Total"):
            hr[(r["fy"], r["symbol"], r["row"], r["col"][:2])] = (num(r["final_value"]), r["status"])
    out = []
    for (fy, sym, row, per), (hv, hs) in sorted(hr.items()):
        qfy = fy if per == "CY" else _prev(fy)
        qv, qs = q20.get((qfy, sym, row), (None, ""))
        if hv is None or qv is None:
            res = "Q20 not available" if qv is None and hv is not None else "No training figure"
        elif hv == qv:
            res = "Match"
        else:
            res = "Differs"
        out.append({"fy": fy, "symbol": sym, "row": row, "period": "Current FY" if per == "CY" else "Previous FY",
                    "q20_fy": qfy, "training_total": hv, "training_status": hs, "q20_total": qv, "q20_status": qs,
                    "difference": (hv - qv) if hv is not None and qv is not None else None, "result": res})
    return out
