"""Principle 5, Essential Indicator 2: Details of minimum wages paid to employees and workers.

Rows: {Emp|Wrk}_{Permanent|OtherThanPermanent}_{All|Male|Female} ("All" = the Permanent / Other than permanent
sub-total line, often not printed). Columns per year (CY, PY): Total (A), Equal to minimum wage No. (B) and % (B/A),
More than minimum wage No. (C) and % (C/A)."""
import re

from ..spec import Cell, Row, Section

AX = "MinimumWagesEmployeesAndWorkersAxis"
MW = "MinimumWagesAxis"
G = "GenderAxis"
NUM = "NumberOfEmployeesOrWorkersRelatedToMinimumWages"
PCT = "PercentageOfEmployeesOrWorkersRelatedToMinimumWages"
GROUPS = ("Permanent", "OtherThanPermanent")
GENDERS = {"All": "GenderMember", "Male": "MaleMember", "Female": "FemaleMember"}
COLS = ("Total", "EqualNo", "EqualPct", "MoreNo", "MorePct")

OTP = r"other[\s-]+than[\s-]+(?:permanent|(?:[\d,.]+|na|nil|-)(?:\s[^\n]*)?\n\s*permanent\b)"   # label may wrap ("Other than 295 ..\npermanent")
WRK = r"(?im:^)\W*(?:[a-d]\s*[.)]\s*)?(?:workers\s*\**\s*(?:\(\s*includ[^\n]*|:)?[ \t]*(?m:$)|(?:permanent|other[\s-]+than[\s-]+permanent)\s+workers\b)"
END = r"details\s+of\s+remuneration|median\s+remuneration|remuneration\s*/\s*salary\s*/\s*wages|gross\s+wages\s+paid"
_NUM = r"^\W*(?:\d{1,2}\W*)?(?:[a-d]\s*[.)]\s*)?"
LABELS = {"All": None, "Male": _NUM + r"male\b", "Female": _NUM + r"female\b"}
GROUP_LABEL = {"Permanent": _NUM + r"permanent\b", "OtherThanPermanent": _NUM + r"other[\s-]+than\b(?:[\s-]+permanent\b|(?=\s+(?:[\d,.]+|na|nil|-)(?:\s|$)))"}


def _cells(who, grp, gender):
    d0 = ((AX, f"{grp}{who}Member"), (G, GENDERS[gender]))
    out = []
    for per, p in (("current", "CY"), ("previous", "PY")):
        out.append(Cell(f"{p}/Total", NUM, "count", per, d0 + ((MW, "TotalMinimumWagesMember"),)))
        for k, m in (("Equal", "EqualToMinimumWageMember"), ("More", "MoreThanMinimumWageMember")):
            d = d0 + ((MW, m),)
            out += [Cell(f"{p}/{k}No", NUM, "count", per, d), Cell(f"{p}/{k}Pct", PCT, "percent", per, d)]
    return tuple(out)


def _anchors(pre, grp):
    """(after, before) regexes on the text above a label line, placing it in the right sub-table."""
    if pre == "Emp":
        return (None, OTP + "|" + WRK + "|" + END) if grp == "Permanent" else (OTP, WRK + "|" + END)
    w = r"(?:" + WRK + r")"
    return (w, w + r"[\s\S]*" + OTP + "|" + END) if grp == "Permanent" else (w + r"[\s\S]*" + OTP, END)


def _rows():
    rows = []
    for pre, who in (("Emp", "Employees"), ("Wrk", "Workers")):
        for grp in GROUPS:
            after, before = _anchors(pre, grp)
            for g in GENDERS:
                lab = GROUP_LABEL[grp] if g == "All" else LABELS[g]
                rows.append(Row(f"{pre}_{grp}_{g}", lab, _cells(who, grp, g), after=after, before=before))
    return rows


FLAGGED = ("MISMATCH", "MISTAGGED", "SCALE_ERROR", "UNIT_MISMATCH")


def _num(x):
    try:
        x = float(x)
        return None if x != x else x
    except (TypeError, ValueError):
        return None


def _same(col, a, b):
    """Equal within PDF rounding: counts exactly, percentages to the printed precision."""
    return abs(a - b) <= (0.51 if col.endswith("Pct") else 0.5)


def _identities(key):
    """(cells, test) arithmetic identities involving cell key=(row, col)."""
    row, col = key
    pre, grp, g = row.split("_")
    p, what = col.split("/")
    near = lambda a, b, tol: abs(a - b) <= tol
    A, B, C = (row, f"{p}/Total"), (row, f"{p}/EqualNo"), (row, f"{p}/MoreNo")
    PB, PC = (row, f"{p}/EqualPct"), (row, f"{p}/MorePct")
    out = [((A, B, C), lambda v: near(v[A], v[B] + v[C], 0.5))]
    for N, P in ((B, PB), (C, PC)):
        out.append(((A, N, P), lambda v, N=N, P=P: near(v[P], 100 * v[N] / v[A], 1.01) if v[A] else v[P] == 0))
    if not what.endswith("Pct"):                     # sub-total = Male + Female (an "Others" gender may fill a gap)
        c = [(f"{pre}_{grp}_{x}", col) for x in ("All", "Male", "Female")]
        out.append((tuple(c), lambda v, c=c: -0.5 <= v[c[0]] - v[c[1]] - v[c[2]] <= max(1, 0.01 * v[c[0]])))
    return out


def _fits(k, vals):
    res = [t(vals) for cells, t in _identities(k) if all(vals.get(c) is not None for c in cells)]
    return all(res) if res else None


def positional(pdf, page):
    """Second, independent reading: a data row has exactly 10 figures (5 per year), read by position.
    Headings ("Other than permanent", "Workers") printed out of place (interleaved text, CDSL) only take effect at
    the next Male line or sub-total figures. A figures-only line right after a heading is that group's sub-total.
    Abandons the table if a label line has more than 10 numbers (2-column page). {row: (values, raw tokens)}."""
    from ..engine import numbers, page_texts
    texts = page_texts(pdf)
    out = {}
    pre, grp = "Emp", "Permanent"
    pend = None                     # (pre, grp) announced by a heading, not yet in effect
    wrapped = False
    for pg in (page, page + 1):
        if not pg or pg > len(texts) or not texts[pg - 1]:
            continue
        t = texts[pg - 1]
        if pg == page:
            m = re.search(SECTION.hint, t, re.I)
            if not m:
                return out
            t = t[m.start():]
        e = re.search(END, t, re.I)
        t = t[:e.start()] if e else t
        for line in t.splitlines():
            s = re.sub(r"\bN\s*/\s*A\b", "NA", line.strip(), flags=re.I)
            if re.search(r"\bemployees\s*(?:&|and)\s*workers\W*$", s, re.I) and len(s) < 60 \
                    and not re.search(r"paid|format|complaint|made by|number|turnover|differently|wellbeing", s, re.I):
                out["_combined"] = True   # one category for employees and workers together: rows can't be mapped
            if re.search(WRK, s, re.I) and not re.match(r"^\W*(?:permanent|other)", s, re.I):
                pend = ("Wrk", "Permanent")
                continue
            if re.match(r"^\W*other[\s-]+than\W*$", s, re.I):     # wrapped "Other than / Permanent"
                pend, wrapped = ((pend or (pre, grp))[0], "OtherThanPermanent"), True
                continue
            if wrapped and re.match(r"^\W*permanent\W*$", s, re.I):
                wrapped = False
                continue
            if wrapped and re.match(r"^[\d,.\-–—\s%]*(?:(?:na|nil)\b[\d,.\-–—\s%]*)*$", s, re.I) and numbers(s, keep_years=True):
                pass                      # "Other than / <figures> / Permanent": figures between the two label lines
            else:
                wrapped = bool(re.match(r"^\W*other[\s-]+than\b(?![\s-]+permanent)", s, re.I))   # "Other than 295 ..\npermanent"
            key, lm = None, None
            for g in ("Male", "Female"):
                lm = re.match(LABELS[g], s, re.I)
                if lm:
                    key = g
                    break
            if key is None:
                for gr, lab in GROUP_LABEL.items():
                    lm = re.match(lab, s, re.I)
                    if lm and 0 < len(numbers(s[lm.end():], keep_years=True)) != 10:
                        lm = None                 # label with another table's figures (2-column page): not a heading
                        break
                    if lm:
                        p2 = "Wrk" if re.search(r"\bworkers\b", s, re.I) else "Emp" if re.search(r"\bemployees\b", s, re.I) \
                            else (pend[0] if pend else pre)
                        if p2 == "Emp" and gr == "Permanent" and (pend or (pre, grp)) == ("Emp", "OtherThanPermanent"):
                            p2 = "Wrk"            # table repeated for workers without a "Workers" heading
                        pend, key = (p2, gr), "All"
                        break
            ns = numbers(s[lm.end():] if lm else s, keep_years=True)
            if key is None:
                if len(ns) == 10 and pend and re.match(r"^[\d,.\-–—\s%NAnil]+$", s, re.I):
                    key = "All"           # figures-only line under a heading: the sub-total
                else:
                    continue
            if len(ns) > 10:
                return {}
            if pend and (key == "Male" or (key == "All" and len(ns) == 10)):
                (pre, grp), pend = pend, None
            if len(ns) == 10:
                if f"{pre}_{grp}_{key}" in out:
                    out["_repeat"] = True     # table printed again (per entity / scope): PDF can't overrule XBRL
                else:
                    out[f"{pre}_{grp}_{key}"] = ([n.raw for n in ns], [n.text for n in ns])
        if e or (pg == page and len(out) >= 8):     # table ended on this page
            break
    return out


_PCOLS = [f"{p}/{c}" for p in ("CY", "PY") for c in COLS]


def _row_ok(v):
    for i in (0, 5):
        a, b, pb, c, pc = v[i:i + 5]
        if abs(a - b - c) > 0.5:
            return False
        for n, p in ((b, pb), (c, pc)):
            if not (abs(p - 100 * n / a) <= 1.01 if a else p == 0):
                return False
    return True


def reconcile(recs, pdf):
    """Positional reading as a second, independent reading (same consensus idea as the workforce table)."""
    by = {(r["row"], r["col"]): r for r in recs}
    pages = [int(_num(r["pdf_page"])) for r in recs if _num(r.get("pdf_page"))]
    if not pdf or not pages:
        return
    pos = positional(pdf, max(set(pages), key=pages.count))
    why = ("the PDF prints this table more than once (per entity/scope)" if pos.pop("_repeat", False) else None)
    if pos.pop("_combined", False):
        why = "the PDF reports employees and workers together in one category, so its rows don't map to the XBRL rows"
    if why:
        combined = why.startswith("the PDF reports")
        for r in recs:
            if r["status"] in FLAGGED or (combined and r["status"] == "MATCH"):
                r.update(status="PDF_UNCONFIRMED", final_value=r["xbrl_value"], note=(r["note"] + "; " if r["note"]
                         else "") + why + "; XBRL kept: review")
        return
    # the positional row is the same PDF row as the line parser's if they agree on its Total (either year)
    anchored = {row for row, (vals, _) in pos.items() for j, p in ((0, "CY"), (5, "PY"))
                if (t := by.get((row, f"{p}/Total"))) and _num(t["pdf_value"]) is not None
                and _same("Total", _num(t["pdf_value"]), vals[j])}
    for row, (vals, raws) in pos.items():
        pre, grp, g = row.split("_")
        sib = [pos.get(f"{pre}_{grp}_{x}") for x in ("All", "Male", "Female")]
        for i, c in enumerate(_PCOLS):
            r = by.get((row, c))
            if r is None:
                continue
            xv, pv, lp = _num(r["xbrl_value"]), vals[i], _num(r["pdf_value"])
            add = lambda n, r=r: (r["note"] + "; " if r["note"] else "") + n
            if xv is None:
                continue
            col_ok, tot = None, None
            if sib[1] and sib[2] and not c.endswith("Pct"):      # sub-total: positional, else the line parser's
                tr = by.get((f"{pre}_{grp}_All", c))
                tot = (sib[0][0][i], sib[0][1][i]) if sib[0] else \
                    (_num(tr["pdf_value"]), tr["pdf_raw"]) if tr and _num(tr["pdf_value"]) is not None else None
                if tot:
                    col_ok = -0.5 <= tot[0] - sib[1][0][i] - sib[2][0][i] <= max(1, 0.01 * tot[0])
            if _same(c, xv, pv):
                if r["status"] not in ("MATCH", "NOT_REPORTED"):
                    r.update(status="MATCH", final_value=r["xbrl_value"], pdf_value=pv, pdf_raw=raws[i],
                             note=add("XBRL confirmed by positional reading of the row"))
            elif col_ok is False and not c.endswith("Pct"):
                r.update(status="PDF_UNCONFIRMED", final_value=r["xbrl_value"], pdf_value=pv, pdf_raw=raws[i],
                         note=add(f"PDF table doesn't add up (Male {sib[1][1][i]} + Female {sib[2][1][i]} ≠ "
                                  f"{tot[1]}; misprint or misread): review manually, XBRL kept"))
            elif lp is not None and _same(c, lp, pv):
                if r["status"] not in FLAGGED:
                    r.update(status="MISMATCH", final_value=pv)
                r["note"] = add("PDF value confirmed by positional reading")
            else:
                if _row_ok(vals) and (col_ok or (col_ok is None and row in anchored)):
                    r.update(status="MISMATCH", confidence="medium", pdf_value=pv, pdf_raw=raws[i], final_value=pv,
                             note=add(f"positional reading {raws[i]} (row adds up"
                                      + (", Male + Female = sub-total" if col_ok else "")
                                      + f"); line parser had read {r['pdf_raw']}"))
                else:
                    r.update(status="PDF_UNCONFIRMED", final_value=r["xbrl_value"],
                             note=add(f"PDF readings differ (line parser {r['pdf_raw']}, positional {raws[i]}) "
                                      "and the positional row does not add up; XBRL kept"))
    # sub-total line not printed (common): the PDF's Male + Female stands in for it (counts), and its % from those
    for pre in ("Emp", "Wrk"):
        for grp in GROUPS:
            for p in ("CY", "PY"):
                rows = [f"{pre}_{grp}_{x}" for x in ("All", "Male", "Female")]
                der = {}
                for c in ("Total", "EqualNo", "MoreNo"):
                    m, f = by.get((rows[1], f"{p}/{c}")), by.get((rows[2], f"{p}/{c}"))
                    if m and f and m["status"] in ("MATCH", "MISMATCH") and f["status"] in ("MATCH", "MISMATCH") \
                            and _num(m["pdf_value"]) is not None and _num(f["pdf_value"]) is not None:
                        der[c] = _num(m["pdf_value"]) + _num(f["pdf_value"])
                if der.get("Total"):
                    for c, n in (("EqualPct", "EqualNo"), ("MorePct", "MoreNo")):
                        if n in der:
                            der[c] = 100 * der[n] / der["Total"]
                for c, v in der.items():
                    a = by.get((rows[0], f"{p}/{c}"))
                    xa = _num(a["xbrl_value"]) if a else None
                    if not a or a["status"] != "PDF_NOT_FOUND" or xa is None:
                        continue
                    gap_ok = not c.endswith("Pct") and xa > v and xa - v <= max(1, 0.01 * xa)   # "Others" gender
                    if abs(xa - v) <= (1.01 if c.endswith("Pct") else 0.5) or gap_ok:
                        a.update(status="MATCH", confidence="medium", pdf_value=round(v, 2), final_value=a["xbrl_value"],
                                 note="no sub-total line in the PDF; XBRL equals the PDF's Male + Female")
                    elif all(f"{pre}_{grp}_{x}" in pos and _row_ok(pos[f"{pre}_{grp}_{x}"][0]) for x in ("Male", "Female")):
                        a.update(status="MISMATCH", confidence="medium", pdf_value=round(v, 2), pdf_raw=str(round(v, 2)), final_value=round(v, 2),
                                 note="no sub-total line in the PDF; PDF Male + Female (both rows read twice and "
                                      "adding up) differ from XBRL")
    # a lone line-parser reading never overrules XBRL when the positional reader read the table but not this row
    fv = {(r["row"], r["col"]): _num(r["final_value"]) for r in recs}
    for r in recs:
        k = (r["row"], r["col"])
        if r["row"] not in pos and r["status"] in FLAGGED and "Male + Female" not in (r["note"] or ""):
            xv, pv = _num(r["xbrl_value"]), _num(r["pdf_value"])
            if pv is not None and xv is not None and _fits(k, {**fv, k: pv}) is True and _fits(k, {**fv, k: xv}) is False:
                r["note"] = (r["note"] + "; " if r["note"] else "") + "PDF value fits the table's totals/percentages, XBRL doesn't"
            else:
                r.update(status="PDF_UNCONFIRMED", final_value=r["xbrl_value"], note=(r["note"] + "; " if r["note"]
                         else "") + "single PDF reading (positional reader did not find this row); XBRL kept")
    for r in recs:                  # % printed with fewer decimals than XBRL: rounding, not an error
        x, p = _num(r["xbrl_value"]), _num(r["pdf_value"])
        if r["col"].endswith("Pct") and r["status"] == "MISMATCH" and x is not None and p is not None and _same("Pct", x, p):
            r.update(status="MATCH", final_value=r["xbrl_value"], note=(r["note"] + "; " if r["note"] else "")
                     + "rounding difference only")


def check_arithmetic(recs):
    """Keep XBRL when the PDF reading breaks the table's arithmetic (A = B + C, % = No. / A, sub-total = Male +
    Female) while the XBRL figure satisfies it; 'tag shifted' needs an exact match; % > 100 is a misread."""
    by = {(r["row"], r["col"]): r for r in recs}
    xv = {k: _num(r["xbrl_value"]) for k, r in by.items()}
    for k, r in by.items():
        if r["status"] == "MISTAGGED":
            m = re.search(r"belongs to PDF row '(\w+)'", r["note"] or "")
            other = by.get((m.group(1), k[1])) if m else None
            if other is None or _num(other["pdf_value"]) != xv[k]:
                r["status"] = "MISMATCH"
                r["note"] = re.sub(r";?\s*XBRL value belongs to PDF row '\w+' \(tag shifted\)", "", r["note"] or "").strip("; ")
    for k, r in by.items():
        if k[1].endswith("Pct") and r["status"] in FLAGGED and (_num(r["pdf_value"]) or 0) > 100.5:
            r.update(status="PDF_NOT_FOUND", final_value=r["xbrl_value"], pdf_value=None,
                     note=(r["note"] + "; " if r["note"] else "") + f"PDF read ({r['pdf_raw']}) is not a percentage; using XBRL")
    for _ in range(3):
        changed = False
        fv = {k: _num(r["final_value"]) for k, r in by.items()}
        for k, r in by.items():
            pv = _num(r["pdf_value"])
            if r["status"] not in FLAGGED or xv[k] is None or pv is None:
                continue
            if _fits(k, {**fv, k: xv[k]}) is True and _fits(k, {**fv, k: pv}) is False:
                r.update(status="MATCH", confidence="low", final_value=r["xbrl_value"],
                         note=(r["note"] + "; " if r["note"] else "") + f"PDF read ({r['pdf_raw']}) breaks the table's "
                         "totals/percentages, XBRL satisfies them: likely PDF misread, XBRL kept")
                changed = True
        if not changed:
            break
    for k, r in by.items():
        if r["status"] in ("PDF_NOT_FOUND", "PDF_UNCONFIRMED") and xv[k] is not None and _fits(k, xv) is False:
            r.update(status="XBRL_INCONSISTENT", confidence="low", note=(r["note"] + "; " if r["note"] else "")
                     + "PDF row not readable and the XBRL figures don't add up: review")


def _post(recs, pdf):
    reconcile(recs, pdf)
    check_arithmetic(recs)


SECTION = Section(
    name="minwage",
    title="Minimum wages paid to employees & workers (P5 EI-2)",
    hint=r"minimum\s+wages\s+paid\s+to\s+(?:the\s+)?(?:employees|workers)",
    end=END,
    max_lines=90,
    post=lambda recs, pdf=None: _post(recs, pdf),
    rows=tuple(_rows()),
)
