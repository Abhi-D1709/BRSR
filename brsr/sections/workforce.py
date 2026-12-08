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
    # differently-abled row whose PDF reading copies the regular Employees/Workers row (the reader picked up the
    # same-named row of table 20(a), e.g. when 20(b) has no numbers): wrong table, keep XBRL
    for row in {k[0] for k in by if k[0].startswith("DA")}:
        pairs = [(num(by[(row, c)]["pdf_value"]), num(by[(row[2:], c)]["final_value"]))
                 for c in ("Total", "Male/Number", "Female/Number") if (row, c) in by and (row[2:], c) in by]
        pairs = [(p, q) for p, q in pairs if p is not None and q is not None]
        if pairs and all(p == q for p, q in pairs) and any(p for p, _ in pairs):
            for k, r in by.items():
                if k[0] == row and r["status"] in FLAGGED:
                    r.update(status="PDF_UNCONFIRMED", confidence="low", final_value=r["xbrl_value"], note=(
                        r["note"] + "; " if r["note"] else "") + f"PDF read ({r['pdf_raw']}) repeats the "
                        f"{row[2:]} row of the all-employees/workers table, not the differently abled table; XBRL kept")
    # PDF row unreadable: still check the XBRL figures against the table's arithmetic
    for k, r in by.items():
        if r["status"] in ("PDF_NOT_FOUND", "PDF_UNCONFIRMED") and not k[1].endswith("Pct") and xv[k] is not None:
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
    # whole row replaced from the PDF (e.g. ABCAPITAL prints "-" in the Total row although Permanent + Other = 8,230):
    # cell by cell the PDF row looks consistent (0 = 0 + 0), so test the row as a unit. If putting the row's XBRL
    # figures back makes every Permanent + Other = Total column hold (and the row's Total = Male + Female), while the
    # PDF row breaks a column, the PDF row is wrong: keep XBRL for the whole row
    fv = {k: num(r["final_value"]) for k, r in by.items()}
    for row in {k[0] for k, r in by.items() if r["status"] in FLAGGED}:
        pre = row.split("_")[0]
        flagged = [k for k, r in by.items() if k[0] == row and r["status"] in FLAGGED and xv[k] is not None]
        withx = {**fv, **{k: xv[k] for k in flagged}}

        def col_ok(vals, col):
            c = [(f"{pre}_{x}", col) for x in ("Permanent", "OtherThanPermanent", "Total")]
            if any(vals.get(k) is None for k in c):
                return None
            return abs(vals[c[2]] - vals[c[0]] - vals[c[1]]) <= 0.5
        cols = [col_ok(withx, c) for c in ("Total", "Male/Number", "Female/Number")]
        pdfc = [col_ok(fv, c) for c in ("Total", "Male/Number", "Female/Number")]
        T, M, F = (row, "Total"), (row, "Male/Number"), (row, "Female/Number")
        row_ok = None in (withx.get(T), withx.get(M), withx.get(F)) or -1 <= withx[T] - withx[M] - withx[F] <= max(1, 0.01 * withx[T])
        if any(c is not None for c in cols) and all(c is not False for c in cols) and row_ok and False in pdfc:
            for k in flagged:
                r = by[k]
                r.update(status="MATCH", confidence="low", final_value=r["xbrl_value"], note=(
                    r["note"] + "; " if r["note"] else "") + f"PDF row ({r['pdf_raw']}) breaks Permanent + Other than "
                    "permanent = Total while the XBRL row satisfies it: PDF error/misread, XBRL kept")
    # the PDF's own row doesn't add up (AMRUTANJAN FY25 prints Permanent 631 = 494 + 31): no reading can be trusted,
    # so don't show that row, or cells of its table where XBRL was kept against the PDF, as verified. Figures unchanged.
    pv = {k: num(r["pdf_value"]) for k, r in by.items()}
    for pre in {k[0].split("_")[0] for k in by}:
        bad = []
        for x in ("Permanent", "OtherThanPermanent", "Total"):
            row = f"{pre}_{x}"
            t, m, f = pv.get((row, "Total")), pv.get((row, "Male/Number")), pv.get((row, "Female/Number"))
            if None not in (t, m, f) and t and abs(t - m - f) > max(1, 0.01 * t):
                bad.append((row, f"{x}: {m:g} + {f:g} ≠ {t:g}"))
        if not bad:
            continue
        def differs(k):
            fvk = num(by[k]["final_value"])
            return pv[k] is not None and fvk is not None and not (
                abs(pv[k] - fvk) <= (1.01 if k[1].endswith("Pct") else 0.5))
        # only where our final figures disagree with the PDF reading (if XBRL = PDF everywhere, nothing to review)
        rows = {b[0] for b in bad if any(differs(k) for k in by if k[0] == b[0])}
        why = "PDF table doesn't add up (" + "; ".join(b[1] for b in bad) + "; misprint or misread): review manually"
        for k, r in by.items():
            if not k[0].startswith(pre + "_") or k[0].split("_")[0] != pre:
                continue
            kept_xbrl = r["status"] == "MATCH" and differs(k)
            if ((k[0] in rows and r["status"] in ("MATCH", "PDF_UNCONFIRMED")) or kept_xbrl) \
                    and "PDF table doesn't add up" not in (r["note"] or ""):
                r.update(status="PDF_UNCONFIRMED", confidence="low",
                         note=(r["note"] + "; " if r["note"] else "") + why)
    # a row missed in the PDF lets its neighbour's numbers slide into another row (BBOX: the differently abled
    # Permanent row read as Other than permanent). Column Permanent + Other = Total holds in XBRL but not in the
    # final values, and one of its rows was not found in the PDF: keep XBRL for the flagged cells of that column
    fv = {k: num(r["final_value"]) for k, r in by.items()}
    bad = set()
    for pre in {k[0].split("_")[0] for k in by}:
        for col in ("Total", "Male/Number", "Female/Number"):
            c = [(f"{pre}_{x}", col) for x in ("Permanent", "OtherThanPermanent", "Total")]
            if not all(k in by for k in c) or any(xv[k] is None or fv[k] is None for k in c):
                continue
            ok = lambda v: abs(v[c[2]] - v[c[0]] - v[c[1]]) <= 0.5
            if ok(xv) and not ok(fv) and any(by[k]["status"] == "PDF_NOT_FOUND" for k in c):
                bad |= {k for k in c if by[k]["status"] in FLAGGED}
    rows = {k[0] for k in bad}
    for k, r in by.items():
        if k in bad or (k[0] in rows and k[1].endswith("Pct") and r["status"] in FLAGGED):
            r.update(status="PDF_UNCONFIRMED", confidence="low", final_value=r["xbrl_value"], note=(
                r["note"] + "; " if r["note"] else "") + f"PDF read ({r['pdf_raw']}) makes Permanent + Other than "
                "permanent differ from Total while XBRL adds up, and a row of this table was not found in the PDF "
                "(numbers likely read into the wrong row); XBRL kept")


def _post(recs, pdf):
    if pdf:
        from ..tablereaders import reconcile
        reconcile(recs, pdf)
    check_arithmetic(recs)


SECTION = Section(
    name="workforce",
    title="Employees & workers incl. differently abled (Section A, Q20)",
    hint=EMP,
    end=r"participation\s*/\s*inclusion\s*/\s*representation\s+of\s+women",
    max_lines=140,
    post=lambda recs, pdf=None: _post(recs, pdf),
    rows=tuple(
        _table("Emp", "Employees", *_A1, after=None, before=WRK + "|" + DEMP)
        + _table("Wrk", "Workers", *_A1, after=WRK, before=DEMP)
        + _table("DAEmp", "Employees", *_A2, after=DEMP, before=DWRK)
        + _table("DAWrk", "Workers", *_A2, after=DWRK, before=END)
    ),
)
