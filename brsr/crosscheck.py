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


FILLED = "Q20_FILLED"


def fill_from_q20(rows: list[dict]) -> int:
    """The training table's Total (A)/(C) is a headcount. Where the PDF prints 0 / '-' / Nil for it but Q20 (same
    FY; previous FY filing for the PY column) has the headcount, use the Q20 figure; then recompute the Total row
    (Permanent + Other, if it equalled that sum before) and the % (Covered / Total) of changed rows. Such cells get
    status Q20_FILLED and a note: the value is added, not read from the PDF. Returns the number of cells changed."""
    num = lambda x: float(x) if x not in (None, "") and x == x and str(x) != "nan" else None
    q20 = {(r["fy"], r["symbol"], r["row"]): num(r["final_value"]) for r in rows
           if r["section"] == "workforce" and r["col"] == "Total"}
    hr: dict = {}
    for r in rows:
        if r["section"] == "hrtraining":
            hr[(r["fy"], r["symbol"], r["row"], r["col"])] = r
    n = 0

    def mark(r, val, why):
        nonlocal n
        r.update(status=FILLED, confidence="low", final_value=round(val, 2),
                 note=((r.get("note") or "") + "; " if r.get("note") else "") + why)
        n += 1
    for fy, sym in {(k[0], k[1]) for k in hr}:
        for per in ("CY", "PY"):
            qfy = fy if per == "CY" else _prev(fy)
            for pre in ("Emp", "Wrk"):
                cell = lambda x, c: hr.get((fy, sym, f"{pre}_{x}", f"{per}/{c}"))
                P, O, T = (cell(x, "Total") for x in ("Permanent", "OtherThanPermanent", "Total"))
                if not (P and O and T):
                    continue
                old = {id(c): num(c["final_value"]) for c in (P, O, T)}
                changed = []
                for x, c in (("Permanent", P), ("OtherThanPermanent", O)):
                    q = q20.get((qfy, sym, f"{pre}_{x}"))
                    if old[id(c)] == 0 and q:
                        mark(c, q, f"added from Q20 headcount ({q:g}, FY {qfy}): the PDF shows 0/'-' here; not from the PDF")
                        changed.append(x)
                p, o, t = (num(c["final_value"]) for c in (P, O, T))
                if changed and None not in (p, o, t) and old[id(T)] is not None and \
                        abs(old[id(T)] - old[id(P)] - old[id(O)]) <= 0.5 and abs(t - p - o) > 0.5:
                    mark(T, p + o, f"Total recomputed as Permanent + Other after adding Q20 headcount(s); PDF shows {old[id(T)]:g}")
                    changed.append("Total")
                elif t == 0 and (q := q20.get((qfy, sym, f"{pre}_Total"))) and not (p or o):
                    mark(T, q, f"added from Q20 headcount ({q:g}, FY {qfy}): the PDF shows 0/'-' here; not from the PDF")
                    changed.append("Total")
                for x in changed:                     # % covered of the changed rows
                    tot, cov, pct = (hr.get((fy, sym, f"{pre}_{x}", f"{per}/{c}")) for c in ("Total", "Covered", "Pct"))
                    if tot and cov and pct and num(tot["final_value"]) and num(cov["final_value"]) is not None:
                        v = 100 * num(cov["final_value"]) / num(tot["final_value"])
                        if num(pct["final_value"]) is None or abs(v - num(pct["final_value"])) > 0.01:
                            mark(pct, v, "% recomputed as Covered / Total after adding Q20 headcount; not from the PDF")
    return n
