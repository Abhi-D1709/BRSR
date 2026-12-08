"""Principle 5, Essential Indicator 1: Employees and workers provided training on human rights issues and policies."""
import re

from ..spec import Cell, Row, Section

AX = "TrainingOnHumanRightsEmployeesAndWorkersAxis"
TOT = "TotalNumberOfEmployeesOrWorkersForTrainingOnHumanRightsIssues"
COV = "NumberOfEmployeesOrWorkersCoveredForProvidedTrainingOnHumanRightsIssues"
PCT = "PercentageOfEmployeesOrWorkersCoveredForProvidedTrainingOnHumanRightsIssues"
_NUM = r"^\W*(?:\d{1,2}\W*)?(?:[a-d]\s*[.)]\s*)?"
LABELS = {"Permanent": _NUM + r"permanent\b", "OtherThanPermanent": r"other[\s-]+than(?:[\s-]+permanent|(?=[ \t]+[\d(]))",   # wrapped "Other than 295 ..\npermanent"
          "Total": _NUM + r"total\b"}
WRK = r"(?im:^)\W*(?:[a-d]\s*[.)]\s*)?workers\W*(?:\(|:|(?m:$))"       # "Workers" sub-heading of the table
END = r"minimum\s+wages"


def _cells(member):
    d = ((AX, member),)
    out = []
    for per, p in (("current", "CY"), ("previous", "PY")):
        out += [Cell(f"{p}/Total", TOT, "count", per, d), Cell(f"{p}/Covered", COV, "count", per, d),
                Cell(f"{p}/Pct", PCT, "percent", per, d)]
    return tuple(out)


def _rows(prefix, who, after, before):
    m = {"Permanent": f"Permanent{who}Member", "OtherThanPermanent": f"OtherThanPermanent{who}Member",
         "Total": f"{who}Member"}
    return [Row(f"{prefix}_{k}", lab, _cells(m[k]), after=after, before=before) for k, lab in LABELS.items()]


def _identities(key):
    """(cells, test) identities of the table involving cell key=(row, col)."""
    row, col = key
    pre = row.split("_")[0]
    p, what = col.split("/")
    out = []
    near = lambda a, b, tol: abs(a - b) <= tol
    if what in ("Total", "Covered"):
        c = [(f"{pre}_{x}", col) for x in ("Permanent", "OtherThanPermanent", "Total")]
        out.append((tuple(c), lambda v, c=c: near(v[c[2]], v[c[0]] + v[c[1]], 0.5)))
    T, C, P = (row, f"{p}/Total"), (row, f"{p}/Covered"), (row, f"{p}/Pct")
    out.append(((T, C), lambda v: v[C] <= v[T] + 0.5))
    out.append(((T, C, P), lambda v: near(v[P], 100 * v[C] / v[T], 1.01) if v[T] else v[P] == 0))
    return out


FLAGGED = ("MISMATCH", "MISTAGGED", "SCALE_ERROR", "UNIT_MISMATCH")


def check_arithmetic(recs):
    """Same rule as the workforce table: a PDF reading that breaks the table's arithmetic (Permanent + Other =
    Total, Covered <= Total, % = Covered / Total) while the XBRL figure satisfies it is a misread: keep XBRL."""
    def num(x):
        try:
            x = float(x)
            return None if x != x else x
        except (TypeError, ValueError):
            return None
    by = {(r["row"], r["col"]): r for r in recs}
    xv = {k: num(r["xbrl_value"]) for k, r in by.items()}

    def fits(k, vals):
        res = [t(vals) for cells, t in _identities(k) if all(c in vals and vals[c] is not None for c in cells)]
        return all(res) if res else None
    for k, r in by.items():         # "tag shifted" needs an exact match (98.4 vs 98.6 is not one)
        if r["status"] == "MISTAGGED":
            m = re.search(r"belongs to PDF row '(\w+)'", r["note"] or "")
            other = by.get((m.group(1), k[1])) if m else None
            if other is None or num(other["pdf_value"]) != xv[k]:
                r["status"] = "MISMATCH"
                r["note"] = re.sub(r";?\s*XBRL value belongs to PDF row '\w+' \(tag shifted\)", "", r["note"] or "").strip("; ")
    for k, r in by.items():
        if k[1].endswith("Pct") and r["status"] in FLAGGED and (num(r["pdf_value"]) or 0) > 100.5:
            r.update(status="PDF_NOT_FOUND", final_value=r["xbrl_value"], pdf_value=None,
                     note=(r["note"] + "; " if r["note"] else "") + f"PDF read ({r['pdf_raw']}) is not a percentage; using XBRL")
    for _ in range(3):
        changed = False
        fv = {k: num(r["final_value"]) for k, r in by.items()}
        for k, r in by.items():
            pv = num(r["pdf_value"])
            if r["status"] not in FLAGGED or xv[k] is None or pv is None:
                continue
            if fits(k, {**fv, k: xv[k]}) is True and fits(k, {**fv, k: pv}) is False:
                r.update(status="MATCH", confidence="low", final_value=r["xbrl_value"],
                         note=(r["note"] + "; " if r["note"] else "") + f"PDF read ({r['pdf_raw']}) breaks the table's "
                         "totals/percentages, XBRL satisfies them: likely PDF misread, XBRL kept")
                changed = True
        if not changed:
            break
    for k, r in by.items():         # PDF unreadable: still check the XBRL figures
        if r["status"] in ("PDF_NOT_FOUND", "PDF_UNCONFIRMED") and xv[k] is not None and fits(k, xv) is False:
            r.update(status="XBRL_INCONSISTENT", confidence="low", note=(r["note"] + "; " if r["note"] else "")
                     + "PDF row not readable and the XBRL figures don't add up: review")


COLS = ("CY/Total", "CY/Covered", "CY/Pct", "PY/Total", "PY/Covered", "PY/Pct")


def _num(x):
    try:
        x = float(x)
        return None if x != x else x
    except (TypeError, ValueError):
        return None


def _same(col, a, b):
    """Equal within PDF rounding: counts exactly, percentages to the printed precision (97 vs 96.96)."""
    return abs(a - b) <= (0.51 if col.endswith("Pct") else 0.5)


def positional(pdf, page):
    """Second, independent reading: every row of this table has exactly 6 figures (Total, Covered, % for both
    years), so a label line with exactly 6 numbers is read by position. {row: (values, raw tokens)}."""
    from ..engine import numbers, page_texts
    texts = page_texts(pdf)
    out = {}
    for pg in [page, page + 1]:                       # table may continue on the next page
        if not pg or pg > len(texts) or not texts[pg - 1]:
            continue
        t = texts[pg - 1]
        m = re.search(SECTION.hint, t, re.I) if pg == page else None
        if pg == page and not m:
            return out
        t = t[m.start():] if m else t
        e = re.search(END, t, re.I)
        t = t[:e.start()] if e else t
        pre = "Wrk" if pg != page and any(k.startswith("Wrk") for k in out) else "Emp"
        for line in t.splitlines():
            if re.search(WRK, line, re.I) and not re.search(r"\d", line):
                pre = "Wrk"
                continue
            for k, lab in LABELS.items():
                lm = re.match(lab, line.strip(), re.I) or (k == "Total" and re.match(r"^\W*total\b", line.strip(), re.I))
                if lm:
                    ns = numbers(line.strip()[lm.end():], keep_years=True)
                    if len(ns) > 6:          # another table's figures on the same line (2-column page)
                        return {}
                    if len(ns) != 6:
                        break
                    if k == "Total" and re.search(r"\bworkers\b", line, re.I):
                        pre = "Wrk"
                    if f"{pre}_{k}" not in out:
                        out[f"{pre}_{k}"] = ([n.raw for n in ns], [n.text for n in ns])
                    break
        if pg == page and len(out) == 6:
            break
    return out


def _row_ok(v):
    """Covered <= Total and % = Covered / Total for both years of one positional row."""
    for i in (0, 3):
        t, c, p = v[i:i + 3]
        if c > t + 0.5 or not (abs(p - 100 * c / t) <= 1.01 if t else p == 0):
            return False
    return True


def reconcile(recs, pdf):
    by = {(r["row"], r["col"]): r for r in recs}
    pages = [int(_num(r["pdf_page"])) for r in recs if _num(r.get("pdf_page"))]
    if not pdf or not pages:
        return
    pos = positional(pdf, max(set(pages), key=pages.count))
    col_ok = {}
    for pre in ("Emp", "Wrk"):
        rs = [pos.get(f"{pre}_{x}") for x in ("Permanent", "OtherThanPermanent", "Total")]
        for i, c in enumerate(COLS):
            if all(rs) and not c.endswith("Pct"):
                col_ok[(pre, c)] = abs(rs[2][0][i] - rs[0][0][i] - rs[1][0][i]) <= 0.5
    for row, (vals, raws) in pos.items():
        for i, c in enumerate(COLS):
            r = by.get((row, c))
            if r is None:
                continue
            xv, pv, lp = _num(r["xbrl_value"]), vals[i], _num(r["pdf_value"])
            add = lambda n: (r["note"] + "; " if r["note"] else "") + n
            if xv is not None and _same(c, xv, pv):
                if r["status"] not in ("MATCH", "NOT_REPORTED"):
                    r.update(status="MATCH", final_value=r["xbrl_value"], pdf_value=pv, pdf_raw=raws[i],
                             note=add("XBRL confirmed by positional reading of the row"))
            elif xv is None:
                continue
            elif lp is not None and _same(c, lp, pv):
                if r["status"] not in FLAGGED:
                    r.update(status="MISMATCH", final_value=pv)
                r["note"] = add("PDF value confirmed by positional reading")
            elif _row_ok(vals) and col_ok.get((row.split("_")[0], c)) is not False:
                r.update(status="MISMATCH", confidence="medium", pdf_value=pv, pdf_raw=raws[i], final_value=pv,
                         note=add(f"positional reading {raws[i]} (row adds up"
                                  + (", column totals add up" if col_ok.get((row.split('_')[0], c)) else "")
                                  + f"); line parser had read {r['pdf_raw']}"))
            else:
                r.update(status="PDF_UNCONFIRMED", final_value=r["xbrl_value"],
                         note=add(f"PDF readings differ (line parser {r['pdf_raw']}, positional {raws[i]}) and the "
                                  "positional row does not add up; XBRL kept"))
    for r in recs:                  # % printed with fewer decimals than XBRL (or vice versa): rounding, not an error
        x, p = _num(r["xbrl_value"]), _num(r["pdf_value"])
        if r["col"].endswith("Pct") and r["status"] == "MISMATCH" and x is not None and p is not None and _same("Pct", x, p):
            r.update(status="MATCH", final_value=r["xbrl_value"], note=(r["note"] + "; " if r["note"] else "")
                     + "rounding difference only")


def _post(recs, pdf):
    reconcile(recs, pdf)
    check_arithmetic(recs)


SECTION = Section(
    name="hrtraining",
    title="Human rights training of employees & workers (P5 EI-1)",
    hint=r"training\s+on\s+human\s+rights",
    end=END,
    max_lines=80,
    post=lambda recs, pdf=None: _post(recs, pdf),
    rows=tuple(_rows("Emp", "Employees", None, WRK + "|" + END) + _rows("Wrk", "Workers", WRK, END)),
)
