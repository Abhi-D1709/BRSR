"""Arithmetic and plausibility checks on the employees & workers table (Section A Q20).

Works on any value set (final values or raw XBRL values): `findings(vals)` where
vals[(fy, symbol, row, col)] = float | None, rows like "Emp_Permanent", cols Total / Male/Number / Male/Pct /
Female/Number / Female/Pct. Returns dicts: fy, symbol, row, level ("Error" | "Review"), type, details.
"""
from __future__ import annotations

PRE = {"Emp": "Employees", "Wrk": "Workers", "DAEmp": "Differently abled employees", "DAWrk": "Differently abled workers"}
KIND = {"Permanent": "Permanent", "OtherThanPermanent": "Other than permanent", "Total": "Total"}
CNT = ("Total", "Male/Number", "Female/Number")


def category(row: str) -> str:
    p, k = row.split("_")
    return f"{PRE[p]} – {KIND[k]}"


def _f(x: float) -> str:
    return f"{x:,.0f}" if x == int(x) else f"{x:,.2f}"


def findings(vals: dict) -> list[dict]:
    out = []
    g = lambda fy, s, r, c: (lambda x: 0.0 if x is None or x != x else float(x))(vals.get((fy, s, r, c)))
    has = lambda fy, s, r, c: vals.get((fy, s, r, c)) is not None and vals.get((fy, s, r, c)) == vals.get((fy, s, r, c))
    cos = sorted({(k[0], k[1]) for k in vals})
    add = lambda fy, s, r, lvl, t, d: out.append({"fy": fy, "symbol": s, "row": r, "level": lvl, "type": t, "details": d})
    for fy, s in cos:
        for pre in PRE:
            for kind in KIND:
                r = f"{pre}_{kind}"
                T, M, F = (g(fy, s, r, c) for c in CNT)
                mp, fp = g(fy, s, r, "Male/Pct"), g(fy, s, r, "Female/Pct")
                pct_ok = T > 0 and abs(mp - 100 * M / T) <= 1 and abs(fp - 100 * F / T) <= 1
                if abs(T - M - F) > 0.5:
                    d = f"Male {_f(M)} + Female {_f(F)} = {_f(M + F)}, Total {_f(T)}"
                    if M + F < T and pct_ok:
                        add(fy, s, r, "Review", "Male + Female below Total, may be other gender", d)
                    else:
                        add(fy, s, r, "Error", "Male + Female ≠ Total", d)
                for lab, p, n in (("Male", mp, M), ("Female", fp, F)):
                    if p > 100.5 or p < 0:
                        add(fy, s, r, "Error", "% above 100 or negative", f"{lab} {_f(p)}%")
                    elif T > 0 and abs(p - 100 * n / T) > 1:
                        add(fy, s, r, "Error", "% does not match count ÷ Total",
                            f"{lab} {_f(p)}% reported, {_f(n)} ÷ {_f(T)} = {100 * n / T:.2f}%")
                    elif T == 0 and p > 0:
                        add(fy, s, r, "Error", "% given but Total is 0", f"{lab} {_f(p)}%")
                bad = [f"{c.split('/')[0]} {_f(x)}" for c in CNT for x in [g(fy, s, r, c)] if x < 0 or x != int(x)]
                if bad:
                    add(fy, s, r, "Error", "Headcount negative or not a whole number", ", ".join(bad))
                if pre.startswith("DA"):
                    base = f"{pre[2:]}_{kind}"
                    over = [f"{c.split('/')[0]}: {_f(g(fy, s, r, c))} differently abled, {_f(g(fy, s, base, c))} overall"
                            for c in CNT if g(fy, s, r, c) > g(fy, s, base, c) + 0.5]
                    if over:
                        add(fy, s, r, "Error", "More differently abled than all staff in category", "; ".join(over))
                    elif kind == "Total" and g(fy, s, base, "Total") >= 50 and T > 0.1 * g(fy, s, base, "Total"):
                        add(fy, s, r, "Review", "Differently abled above 10% of staff", f"{_f(T)} of {_f(g(fy, s, base, 'Total'))}")
                if T == 100 and M + F == 100 and (M or F):
                    add(fy, s, r, "Review", "Total is exactly 100, counts may be percentages", f"Total 100, Male {_f(M)}, Female {_f(F)}")
            # columns
            diffs = []
            for c in CNT:
                P, O, T = (g(fy, s, f"{pre}_{k}", c) for k in KIND)
                if abs(T - P - O) > 0.5:
                    diffs.append(f"{c.split('/')[0]}: {_f(P)} + {_f(O)} = {_f(P + O)}, reported {_f(T)}")
            if diffs:
                add(fy, s, f"{pre}_Total", "Error", "Permanent + Other ≠ Total", "; ".join(diffs))
            perm = [g(fy, s, f"{pre}_Permanent", c) for c in CNT]
            if perm[0] >= 10 and perm == [g(fy, s, f"{pre}_OtherThanPermanent", c) for c in CNT]:
                add(fy, s, f"{pre}_OtherThanPermanent", "Review", "Other than permanent repeats Permanent",
                    "Both rows: " + ", ".join(_f(x) for x in perm))
        if has(fy, s, "Emp_Total", "Total") and g(fy, s, "Emp_Total", "Total") == 0:
            add(fy, s, "Emp_Total", "Error", "No employees reported", "Employees – Total is 0")
        emp = [g(fy, s, "Emp_Total", c) for c in CNT]
        if emp[0] >= 10 and emp == [g(fy, s, "Wrk_Total", c) for c in CNT]:
            add(fy, s, "Wrk_Total", "Review", "Workers repeats Employees", "Both rows: " + ", ".join(_f(x) for x in emp))
    # across years
    fys = sorted({k[0] for k in vals})
    for a, b in zip(fys, fys[1:]):
        for s in sorted({k[1] for k in vals if k[0] == a} & {k[1] for k in vals if k[0] == b}):
            for r in ("Emp_Total", "Wrk_Total"):
                x, y = g(a, s, r, "Total"), g(b, s, r, "Total")
                if max(x, y) >= 100 and (min(x, y) == 0 or max(x, y) >= 5 * min(x, y)):
                    for z in (a, b):
                        add(z, s, r, "Review", "Large change between years", f"{a}: {_f(x)}, {b}: {_f(y)}")
                if min(x, y) >= 50:
                    fx, fy_ = g(a, s, r, "Female/Number"), g(b, s, r, "Female/Number")
                    if abs(100 * fx / x - 100 * fy_ / y) > 25:
                        for z in (a, b):
                            add(z, s, r, "Review", "Large change in female share between years",
                                f"{a}: {_f(fx)} of {_f(x)} ({100 * fx / x:.1f}%), {b}: {_f(fy_)} of {_f(y)} ({100 * fy_ / y:.1f}%)")
                if x >= 50 and [g(a, s, r, c) for c in CNT] == [g(b, s, r, c) for c in CNT]:
                    for z in (a, b):
                        add(z, s, r, "Review", "Same figures in both years", ", ".join(_f(g(b, s, r, c)) for c in CNT))
    return out
