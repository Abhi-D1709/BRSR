"""Section A, Q20 (Q18 in older formats): Employees and workers (incl. differently abled) at the end of the FY."""
import re

from ..spec import Cell, Row, Section

G = "GenderAxis"
_H = r"(?im:^)\W*(?:[a-d]\s*[.)]\s*)?"
_Q = r"\s*(?:\((?!\s*including)[^)\n]{0,30}\)\s*)?"          # "(executives)", "(non-executives)"
EMP = r"employees" + _Q + r"(?:and\s+workers" + _Q + r")?\(\s*including\s+differently"
_BARE = r"(?im:^)\W*workers" + _Q + r":?[ \t]*(?m:$)"   # bare "WORKERS" / "Workers (non-executives)" sub-heading
# table heading "b. Workers (including ...)", but not the wrapped 2nd line of "a. Employees and / workers (including ..."
WRK = _H + r"(?<!and\n)(?<!and \n)workers" + _Q + r"\(\s*including|" + _BARE
DEMP = _H + r"differently[\s-]+abled\s+employees"
DWRK = _H + r"differently[\s-]+abled\s+workers|" + DEMP + r"[\s\S]*" + _BARE
END = r"participation\s*/\s*inclusion|turnover\s+rate"     # next questions (Q21, Q22): end of the table
_NUM = r"^\W*(?:\d{1,2}\W*)?"
LABELS = {"Permanent": _NUM + r"permanent\b", "OtherThanPermanent": r"other[\s-]+than[\s-]+permanent",
          "Total": _NUM + r"total\b"}


def _cells(num, pct, axis, member):
    out = [Cell("Total", num, "count", dims=((G, "GenderMember"), (axis, member)))]
    for g in ("Male", "Female"):
        d = ((G, f"{g}Member"), (axis, member))
        out += [Cell(f"{g}/Number", num, "count", dims=d), Cell(f"{g}/Pct", pct, "percent", dims=d)]
    return tuple(out)


def _table(prefix, who, num, pct, axis, after, before):
    rows = []
    for key, lab in LABELS.items():
        member = {"Permanent": f"Permanent{who}Member", "OtherThanPermanent": f"OtherThanPermanent{who}Member",
                  "Total": f"{who}Member"}[key]
        rows.append(Row(f"{prefix}_{key}", lab, _cells(num, pct, axis, member), after=after, before=before + "|" + END))
    return rows


_A1 = ("NumberOfEmployeesOrWorkersIncludingDifferentlyAbled", "PercentageOfEmployeesOrWorkersIncludingDifferentlyAbled",
       "DetailsOfEmployeesAndWorkersIncludingDifferentlyAbledAxis")
_A2 = ("NumberOfDifferentlyAbledEmployeesOrWorkers", "PercentageOfDifferentlyAbledEmployeesOrWorkers",
       "DetailsOFDifferentlyAbledEmployeesAndWorkersAxis")

FLAGGED = ("MISMATCH", "MISTAGGED", "SCALE_ERROR", "UNIT_MISMATCH")


def _identities(key):
    """Arithmetic identities of the table that involve cell key=(row, col); each is (cells, test(values))."""
    row, col = key
    pre, kind = row.split("_")
    out = []
    near = lambda a, b, tol: abs(a - b) <= tol
    T, M, F = (row, "Total"), (row, "Male/Number"), (row, "Female/Number")
    if col in ("Total", "Male/Number", "Female/Number"):
        # Total >= Male + Female (an "Others" gender column may make up a small gap)
        out.append(((T, M, F), lambda v: -1 <= v[T] - v[M] - v[F] <= max(1, 0.01 * v[T])))
        rows = [f"{pre}_Permanent", f"{pre}_OtherThanPermanent", f"{pre}_Total"]
        c = [(r, col) for r in rows]
        out.append((tuple(c), lambda v, c=c: near(v[c[2]], v[c[0]] + v[c[1]], 0.5)))
    for g in ("Male", "Female"):
        P, N = (row, f"{g}/Pct"), (row, f"{g}/Number")
        if key in (P, N, T):
            out.append(((P, N, T), lambda v, P=P, N=N: near(v[P], 100 * v[N] / v[T], 1.01) if v[T] else v[P] == 0))
    return out


def _holds(key, vals, row_only=False):
    """None if no identity can be evaluated, else whether all evaluable identities hold.
    row_only: only Total = Male + Female of the cell's own row (percentages printed in PDFs are too loosely rounded)."""
    res = [test(vals) for cells, test in _identities(key) if all(vals.get(c) is not None for c in cells)
           and not (row_only and (len({c[0] for c in cells}) > 1 or any(c[1].endswith("Pct") for c in cells)))]
    return all(res) if res else None


def _pdf_fails(key, vals):
    """The PDF reading fails every count identity it takes part in (its row's Total = Male + Female and its
    column's Total = Permanent + Other than permanent). Percentages are ignored (PDFs round them loosely)."""
    res = [test(vals) for cells, test in _identities(key) if all(vals.get(c) is not None for c in cells)
           and not any(c[1].endswith("Pct") for c in cells)]
    return bool(res) and not any(res)


def _fits(key, vals):
    """None if no identity of key can be evaluated; else whether all evaluable ones hold. Counts are checked
    against counts (row and column totals), percentages against count / Total."""
    pct = key[1].endswith("Pct")
    res = [test(vals) for cells, test in _identities(key) if all(vals.get(c) is not None for c in cells)
           and pct == any(c[1].endswith("Pct") for c in cells)]
    return all(res) if res else None


def check_arithmetic(recs):
    """PDF is the source of truth, but a misread PDF row must not overwrite correct XBRL. If the PDF reading of a
    flagged cell breaks the table's own arithmetic while the XBRL figure satisfies it, keep XBRL (low confidence)."""
    def num(x):
        try:
            x = float(x)
            return None if x != x else x
        except (TypeError, ValueError):
            return None
    by = {(r["row"], r["col"]): r for r in recs}
    xv = {k: num(r["xbrl_value"]) for k, r in by.items()}
    for k, r in by.items():         # "tag shifted" needs an exact match for headcounts (1,282 vs 1,285 is not one)
        if r["status"] == "MISTAGGED" and not k[1].endswith("Pct"):
            m = re.search(r"belongs to PDF row '(\w+)'", r["note"] or "")
            other = by.get((m.group(1), k[1])) if m else None
            if other is None or num(other["pdf_value"]) != xv[k]:
                r["status"] = "MISMATCH"
                r["note"] = re.sub(r";?\s*XBRL value belongs to PDF row '\w+' \(tag shifted\)", "", r["note"] or "").strip("; ")
    for k, r in by.items():         # a percentage above 100 is a misread (a year, a headcount): keep XBRL, review
        if k[1].endswith("Pct") and r["status"] in FLAGGED and (num(r["pdf_value"]) or 0) > 100.5:
            r.update(status="PDF_NOT_FOUND", final_value=r["xbrl_value"], pdf_value=None,
                     note=(r["note"] + "; " if r["note"] else "") + f"PDF read ({r['pdf_raw']}) is not a percentage; using XBRL")
    # PDF row unreadable: still check the XBRL figures against the table's arithmetic
    for k, r in by.items():
        if r["status"] == "PDF_NOT_FOUND" and not k[1].endswith("Pct") and xv[k] is not None:
            ok = [test(xv) for cells, test in _identities(k) if all(xv.get(c) is not None for c in cells)
                  and not any(c[1].endswith("Pct") for c in cells)]
            if ok and not all(ok):
                r.update(status="XBRL_INCONSISTENT", confidence="low",
                         note=(r["note"] + "; " if r["note"] else "") + "PDF row not readable and the XBRL figures "
                         "don't add up (Male + Female vs Total, or Permanent + Other vs Total): review")
    for _ in range(3):
        changed = False
        fv = {k: num(r["final_value"]) for k, r in by.items()}
        for k, r in by.items():
            if r["status"] not in FLAGGED or xv[k] is None:
                continue
            # (1) XBRL table consistent and the PDF reading breaks every count identity it is in, or
            # (2) given the table's other final values, XBRL fits all identities and the PDF reading does not
            pv = num(r["pdf_value"])
            if (_holds(k, xv) and _pdf_fails(k, fv)) or \
                    (pv is not None and _fits(k, {**fv, k: xv[k]}) is True and _fits(k, {**fv, k: pv}) is False):
                r.update(status="MATCH", confidence="low", final_value=r["xbrl_value"],
                         note=(r["note"] + "; " if r["note"] else "") + f"PDF read ({r['pdf_raw']}) breaks the table's "
                         "totals/percentages, XBRL satisfies them: likely PDF misread, XBRL kept")
                changed = True
        if not changed:
            break
    _table_checks(by, num)


def _table_checks(by, num):
    """Record in r["check"] every arithmetic rule the final values break (the same checks a reviewer runs)."""
    fv = {k: num(r["final_value"]) for k, r in by.items()}
    g = lambda row, col: fv.get((row, col)) or 0.0
    probs: dict = {k: [] for k in by}
    for pre in ("Emp", "Wrk", "DAEmp", "DAWrk"):
        for kind in ("Permanent", "OtherThanPermanent", "Total"):
            row = f"{pre}_{kind}"
            T, M, F = g(row, "Total"), g(row, "Male/Number"), g(row, "Female/Number")
            if abs(T - M - F) > 0.5:
                msg = f"Male {M:g} + Female {F:g} = {M + F:g} vs Total {T:g}" + (" (gap may be other gender)" if 0 < T - M - F <= max(1, 0.01 * T) else "")
                for c in ("Total", "Male/Number", "Female/Number"):
                    probs.get((row, c), []).append(msg)
            for c, n in (("Male/Pct", M), ("Female/Pct", F)):
                P = g(row, c)
                if P > 100.5 or P < 0:
                    probs.get((row, c), []).append(f"% {P:g} outside 0-100")
                elif T > 0 and abs(P - 100 * n / T) > 1:
                    probs.get((row, c), []).append(f"% {P:g} vs count/Total {100 * n / T:.2f}")
                elif T == 0 and P > 0:
                    probs.get((row, c), []).append(f"% {P:g} given but Total is 0")
            for c in ("Total", "Male/Number", "Female/Number"):
                x = g(row, c)
                if x < 0 or x != int(x):
                    probs.get((row, c), []).append(f"headcount {x:g} not a whole number >= 0")
                if pre.startswith("DA") and x > g(pre[2:] + "_" + kind, c) + 0.5:
                    probs.get((row, c), []).append(f"differently abled {x:g} > all {pre[2:].lower()} {g(pre[2:] + '_' + kind, c):g}")
        for c in ("Total", "Male/Number", "Female/Number"):
            P, O, T = g(f"{pre}_Permanent", c), g(f"{pre}_OtherThanPermanent", c), g(f"{pre}_Total", c)
            if abs(T - P - O) > 0.5:
                for kind in ("Permanent", "OtherThanPermanent", "Total"):
                    probs.get((f"{pre}_{kind}", c), []).append(f"Permanent {P:g} + Other {O:g} = {P + O:g} vs Total {T:g}")
    if g("Emp_Total", "Total") == 0:
        probs.get(("Emp_Total", "Total"), []).append("no employees reported")
    for k, r in by.items():
        r["check"] = "; ".join(probs[k])


SECTION = Section(
    name="workforce",
    title="Employees & workers incl. differently abled (Section A, Q20)",
    hint=EMP,
    end=r"participation\s*/\s*inclusion\s*/\s*representation\s+of\s+women",
    max_lines=140,
    post=check_arithmetic,
    rows=tuple(
        _table("Emp", "Employees", *_A1, after=None, before=WRK + "|" + DEMP)
        + _table("Wrk", "Workers", *_A1, after=WRK, before=DEMP)
        + _table("DAEmp", "Employees", *_A2, after=DEMP, before=DWRK)
        + _table("DAWrk", "Workers", *_A2, after=DWRK, before=END)
    ),
)
