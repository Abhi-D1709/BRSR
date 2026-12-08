"""Section-agnostic engine: XBRL cells -> locate PDF row -> XBRL-guided match -> status.

PDF is the source of truth. For each row we take a text window (label line + continuation
lines up to the next row label) and pull every number out of it. Then:
  1. if the XBRL values appear in the window in column order        -> MATCH
  2. else if a candidate equals XBRL / 10^k (lakh, crore, x1000 ...) -> SCALE_ERROR
  3. else the positional candidate is taken as the PDF value          -> MISMATCH
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

import pdfplumber

from . import fontfix, units
from .spec import Cell, Row, Section
from .xbrl import Fact

# footnote / abbreviation markers: (1) (a) (*) (KMP) (BoD), and bare * # ^
_MARKERS = re.compile(r"\(\s*(?:\d{1,2}|[a-z]|[ivx]{1,4}|\*+|[A-Za-z]{2,5})\s*\)|[*#^@$]+")
_YEAR = re.compile(r"^\W*(?:fy)?\s*(?:(?:19|20)\d\d(?:\s*-\s*\d{2,4})?|\d{2}\s*-\s*\d{2})\W*$", re.I)
_UNIT_WORD = re.compile(r"(?i)^(cr|crores?|lakhs?|lacs?|mn|million)\.?$")
SCALE_FACTORS = {10: "x10", 100: "x100 (lakh<->crore, or %)", 1e3: "x1,000 (thousand / MJ<->GJ)",
                 1e5: "x1 lakh", 1e6: "x1 million", 1e7: "x1 crore", 1e9: "x1 billion"}


# ---------------------------------------------------------------- XBRL side
def periods(facts: list[Fact]) -> dict:
    ends = sorted({f.period_end for f in facts if f.period_end}, reverse=True)
    return {"current": ends[0] if ends else None, "previous": ends[1] if len(ends) > 1 else None}


def index_facts(facts: list[Fact]) -> dict:
    idx = {}
    for f in facts:
        idx.setdefault((f.concept, f.period_end, tuple(sorted(f.dims.items()))), f)
    return idx


def xbrl_value(idx, per, cell: Cell):
    f = idx.get((cell.concept, per.get(cell.period), tuple(sorted(cell.dims))))
    if f is None:
        return None, None
    v = f.as_float()
    if v is None:
        return None, f
    if cell.kind == "percent":
        return v * 100, f  # XBRL stores fractions
    if cell.kind not in ("count", "money"):
        fac = units.xbrl_unit_factor(f.unit)
        if fac is not None:
            v *= fac
    return v, f


# ---------------------------------------------------------------- PDF side
@dataclass
class Num:
    raw: float
    dec: int
    inline_scale: float | None
    text: str


_XREF = re.compile(r"(?i)\b(?:pages?|pg\.?|annexure|schedule|note|section|gri)\s*[-–:#]?\s*[\w.]*\d+(?:\s*(?:to|-|–|&|and)\s*\d+)*")


def numbers(text: str, keep_years: bool = False) -> list[Num]:
    """keep_years: bare 4-digit tokens like 2040 are headcounts, not years (FY ranges and 2019-2027 are still dropped)."""
    text = _XREF.sub(" ", text)
    text = re.sub(r"(?<![\w,.])[`₹DHIJR](?=\d)", "", text)    # rupee glyph glued to a number: "D72,12,288"
    toks = _MARKERS.sub(" ", text).replace("%", " ").split()
    joined: list[str] = []
    for t in toks:
        if joined and _UNIT_WORD.match(t) and units.NUM_RE.fullmatch(joined[-1].replace("₹", "")):
            joined[-1] += " " + t
        else:
            joined.append(t)
    out = []
    for t in joined:
        t = t.strip("~,;:")
        if "cid:" in t:                                         # undecodable glyph ids are not numbers
            continue
        if not t or (_YEAR.match(t) and not (keep_years and re.fullmatch(r"\d{4}", t) and not 2019 <= int(t) <= 2027)) or re.fullmatch(r"\d{1,2}\.|\d+(?:st|nd|rd|th)|\d{1,3}[A-Za-z]{3,}\S*", t, re.I):   # "1." numbering, "31st"
            continue
        p = units.parse_number(t)
        if p is None:
            continue
        _, raw, sc, dec = p
        out.append(Num(raw, dec, sc if units.INLINE_UNIT_RE.search(t) else None, t))
    return out


_PAGES: dict = {}
# footnote numbers glued to words: "withdrawal76 by source", "Water75," (not "Scope1", "m3", "CO2")
_GLUED_FN = re.compile(r"\b(?!scope)([A-Za-z][a-z]{3,})\d{1,3}(?=[\s,.;:)])", re.I)


def _clean(t: str) -> str:
    return _GLUED_FN.sub(r"\1", fontfix.decode(t))


def _candidate_pages(pdf_path: str) -> set[int] | None:
    """Fast pre-filter with poppler's pdftotext: pages matching any section hint (+ next page).
    None (= parse every page) if pdftotext is missing or some section's hint is never found."""
    import shutil
    import subprocess
    from .sections import SECTIONS
    if not shutil.which("pdftotext"):
        return None
    try:
        txt = subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", pdf_path, "-"],
                             capture_output=True, timeout=300).stdout.decode("utf-8", "replace")
    except Exception:
        return None
    pages = [_clean(p) for p in txt.split("\f")]
    keep: set[int] = set()
    for sec in SECTIONS.values():
        rx = re.compile(sec.hint, re.I)
        hits = [i for i, t in enumerate(pages) if rx.search(t)]
        if not hits:
            return None
        for i in hits:
            keep.update((i - 1, i, i + 1, i + 2))
    return keep


def page_texts(pdf_path: str) -> list[str]:
    """Per-page text (pdfplumber). Pages the pre-filter rules out are left empty."""
    if pdf_path not in _PAGES:
        keep = _candidate_pages(pdf_path)
        def one(p, i):
            try:   # dedupe_chars: bold text is often drawn twice ("MMeeddiiaann")
                return p.dedupe_chars().extract_text() or ""
            except Exception:    # pdfminer chokes on some pages (e.g. iLovePDF output): poppler instead
                import subprocess
                try:
                    return subprocess.run(["pdftotext", "-q", "-enc", "UTF-8", "-f", str(i + 1), "-l", str(i + 1),
                                           pdf_path, "-"], capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
                except Exception:
                    return ""
        with pdfplumber.open(pdf_path) as pdf:
            _PAGES[pdf_path] = [_clean(one(p, i)) if keep is None or i in keep else "" for i, p in enumerate(pdf.pages)]
    return _PAGES[pdf_path]


_SCANNED: dict = {}


def is_scanned(pdf_path: str) -> bool:
    """Image-only PDF: almost no extractable text per page."""
    if pdf_path not in _SCANNED:
        import subprocess
        try:
            out = subprocess.run(["pdftotext", "-q", pdf_path, "-"], capture_output=True, timeout=300).stdout
            n = max(1, out.count(b"\f"))
            _SCANNED[pdf_path] = len(out) / n < 100
        except Exception:
            _SCANNED[pdf_path] = False
    return _SCANNED[pdf_path]


_SPLIT: dict = {}


def split_page(pdf_path: str, i: int) -> str:
    """Page text read as two columns (left half, then right half): for 2-column report layouts
    where a table sits beside unrelated prose and its labels start mid-line."""
    key = (pdf_path, i)
    if key not in _SPLIT:
        try:
            with pdfplumber.open(pdf_path) as pdf:
                p = pdf.pages[i].dedupe_chars()
                x0, y0, x1, y1 = p.bbox          # pages can have a non-zero origin (MediaBox offset)
                xm = (x0 + x1) / 2
                _SPLIT[key] = _clean("\n".join((p.crop(b).extract_text() or "") for b in ((x0, y0, xm, y1), (xm, y0, x1, y1))))
        except Exception:                        # pdfminer can't lay out this page
            _SPLIT[key] = ""
    return _SPLIT[key]


def section_text(pages: list[str], sec: Section, pdf_path: str | None = None) -> list[tuple[str, int, int]]:
    """Candidate (text, page_no, hint_offset) blocks: hint page + next page, plus (with pdf_path)
    the same pages read column-wise."""
    rx = re.compile(sec.hint, re.I)
    out, split = [], []
    for i, t in enumerate(pages):
        m = rx.search(t)
        if m:
            nxt = pages[i + 1] if i + 1 < len(pages) else ""
            out.append((t + "\n" + nxt, i + 1, m.start()))
            if pdf_path and len(split) < 6:
                st = split_page(pdf_path, i) + "\n" + (split_page(pdf_path, i + 1) if nxt else "")
                ms = rx.search(st)
                if ms:
                    split.append((st, i + 1, ms.start()))
    return out + split


@dataclass
class Window:
    text: str
    page: int
    header: str


def find_windows(block: str, page: int, hint_pos: int, sec: Section) -> dict:
    """Return {row_key: [Window, ...]} for each label occurrence after the section hint.

    A label starts on line i and may wrap over the next 2 lines (wrapped labels can have the
    row's numbers in between, e.g. "Total electricity PJ 1.15 1.15 / consumption (A)"), but may
    not run into a line where another label starts. Its window runs to the next labelled line.
    """
    lines_all = block.splitlines()
    pos, first = 0, 0
    for i, l in enumerate(lines_all):
        if pos + len(l) >= hint_pos:
            first = i
            break
        pos += len(l) + 1
    pre = lines_all[max(0, first - 3): first]
    lines = lines_all[first: first + sec.max_lines]
    # no hard section end: multi-column PDFs interleave the next question's text into the table.
    # Later occurrences of a label are only used if they match better (see run_section).

    offs = [0]
    for l in lines:
        offs.append(offs[-1] + len(l) + 1)
    text = "\n".join(lines)

    def line_of(ch):
        for k in range(len(lines)):
            if offs[k + 1] > ch:
                return k
        return len(lines) - 1

    # all candidate matches per starting line
    cands: dict[int, list] = {}
    for i in range(len(lines)):
        joined = text[offs[i]: offs[min(i + 3, len(lines))]]
        for r in sec.rows:
            m = r.rx.search(joined)
            if m and m.start() < len(lines[i]):
                cands.setdefault(i, []).append((r, m, line_of(offs[i] + m.end() - 1)))
    starts = set(cands)
    labelled: dict[int, list] = {}
    for i, lst in cands.items():
        block_end = min([k for k in starts if k > i] + [len(lines), i + 4])   # the row's own lines only
        block = "\n".join(lines[i:block_end])
        ok = [c for c in lst if not any(j in starts for j in range(i + 1, c[2] + 1))
              and not (c[0].before and re.search(c[0].before, "\n".join(lines[:i]), re.I))
              and not (c[0].after and not re.search(c[0].after, "\n".join(lines[:i]), re.I))
              and not (c[0].exclude and re.search(c[0].exclude, block, re.I))]
        if ok:
            best = max(c[1].end() - c[1].start() for c in ok)
            labelled[i] = [c for c in ok if c[1].end() - c[1].start() == best]

    first_label = min(labelled) if labelled else 0
    header = "\n".join(pre + lines[:first_label])
    # scale notes printed *below* the table ("Note - Remuneration values are in crores")
    after = "\n".join(lines[first_label: first_label + 25]) if labelled else ""
    note = re.search(r"(?i)(?:values?|amounts?|figures?|remuneration)\s+(?:are\s+|is\s+)?(?:in|stated\s+in)\s+(?:₹|rs\.?|inr)?\s*(crores?|lakhs?|million)", after)
    if note:
        header = f"(in {note.group(1)})\n" + header
    out: dict = {}
    for i in sorted(labelled):
        nxt = min([k for k in labelled if k > i] + [len(lines), i + 6])
        span = "\n".join(lines[i:nxt])
        for row, m, _ in labelled[i]:
            label_txt = m.group(0)
            inner = "\n".join(label_txt.split("\n")[:-1])        # numbers inside a wrapped label
            inner = re.sub(r"(?i)scope\s*[123]\b|\(\s*[A-F](?:\s*\+\s*[A-F])*\s*\)", " ", inner)
            tail = span[min(m.end(), len(span)):]
            if row.before:                                       # the row can't run past the end of its table
                cut = re.search(row.before, tail, re.I)
                if cut:
                    tail = tail[:cut.start()]
            if label_txt.endswith(")"):
                tail = re.sub(r"^\d{1,3}(?=\s)", " ", tail)      # glued footnote "(E)72"
            if row.total_line and len(numbers(tail.split("\n")[0])) < len(row.cells):
                for l in tail.splitlines()[1:]:
                    if re.match(r"^\W*total\b", l, re.I):
                        tail = re.sub(r"^\W*total\b", "", l, flags=re.I)
                        break
            out.setdefault(row.key, []).append(
                Window((inner + "\n" + tail).strip(), page, header + "\n" + span[: m.end()]))
    return out


# ---------------------------------------------------------------- conversion & matching
def _sig_close(v: float, x: float, fact) -> bool:
    """XBRL intensity rounded to its own significant digits (e.g. 0.0000004388 vs PDF 438.77/crore)."""
    digits = fact.value.lstrip("-").replace(".", "").lstrip("0").rstrip("0") if fact is not None else ""
    if len(digits) < 2 or not x:
        return False
    return abs(v - x) <= 0.5 * 10 ** (1 - len(digits)) * abs(x) * (1 + 1e-9)



def convert(n: Num, kind: str, ctx: str, header: str, sec_unit: str | None) -> tuple[float, float]:
    """Convert a PDF number to the XBRL base unit; return (value, tolerance)."""
    if kind == "count":
        f = 1.0
    elif kind == "money":
        hs = units.detect_header_scale(ctx)
        f = n.inline_scale or (hs if hs != 1.0 else units.detect_header_scale(header))
    elif kind in ("energy", "water", "ghg"):
        f = units.quantity_factor(kind, ctx) or units.quantity_factor(kind, header, last=True) or 1.0
    elif kind.startswith("physical:"):    # denominator is company-chosen (FTE, tonne, ...): numerator only
        q = kind.split(":")[1]
        f = units.quantity_factor(q, ctx) or units.quantity_factor(q, header, last=True) or 1.0
    elif kind.startswith("intensity:"):
        q = kind.split(":")[1]
        f = (units.quantity_factor(q, ctx) or units.quantity_factor(q, header, last=True) or 1.0) / units.per_denominator(ctx)
    else:
        f = 1.0
    v = n.raw * f
    tol = 0.5 * 10 ** (-n.dec) * abs(f)
    return v, tol * (1 + 1e-6) + 1e-12


def _scale_hit(xv, pv):
    if not xv or not pv:
        return None
    r = xv / pv
    for fac, name in SCALE_FACTORS.items():
        if math.isclose(r, fac, rel_tol=0.02):
            return f"XBRL is {name} the PDF value"
        if math.isclose(r, 1 / fac, rel_tol=0.02):
            return f"XBRL is 1/{fac:g} of the PDF value ({name})"
    return None


def _close(v: float, x: float, tol: float, dec: int = 0) -> bool:
    """Equal within PDF rounding (<= 1 unit of the last printed digit) and same order of magnitude."""
    if abs(v - x) > 2 * tol:
        return False
    if v and x:
        return 0.5 <= v / x <= 2
    # a bare 0 / Nil / "-" only matches 0 (a lakh-scaled "0" must not absorb 103);
    # "0.00" is a rounded small value and may match a tiny XBRL figure
    return v == x or (v == 0 and dec > 0 and abs(x) <= tol)


def match_row(row: Row, win: Window, idx, per, sec: Section) -> list[dict]:
    nums = numbers(win.text, keep_years=any(c.kind == "count" for c in row.cells))
    ctx = win.header.splitlines()[-1] + " " + win.text
    xv = [xbrl_value(idx, per, c) for c in row.cells]
    conv = lambda n, c: convert(n, c.kind, ctx, win.header, sec.unit_kind)

    # 1. XBRL-guided in-order match
    assigned: dict[int, int] = {}
    rounded: set[int] = set()
    pos = 0
    for ci, c in enumerate(row.cells):
        x = xv[ci][0]
        if x is None:
            continue
        for ni in range(pos, len(nums)):
            v, tol = conv(nums[ni], c)
            if _close(v, x, tol, nums[ni].dec):
                assigned[ci], pos = ni, ni + 1
                break

    # XBRL rounded/truncated to fewer decimals than the PDF (incl. integers): compare in the
    # filing's own units. Only for XBRL values with >= 2 significant digits (a bare 0 is never "rounded").
    for ci, c in enumerate(row.cells):
        x, fact = xv[ci]
        if ci in assigned or not x or fact is None:
            continue
        raw = fact.as_float()
        digits = len(fact.value.split(".")[1].rstrip("0")) if "." in fact.value else 0
        if not raw or len(fact.value.replace(".", "").replace("-", "").strip("0")) < 2:
            continue
        fac = x / raw
        unit = 10 ** -digits
        for ni in range(len(nums)):
            if ni in assigned.values():
                continue
            v, _ = conv(nums[ni], c)
            if v and ((nums[ni].dec > digits and abs(v / fac - raw) < unit * (1 + 1e-9))
                      or (abs(v - x) <= 1e-7 * abs(x) and abs(x) >= 1000)     # last-decimal noise on large values
                      or (c.kind == "percent" and v == round(v) and abs(v - x) < 1 and ni == assigned.get(ci - 1, -9) + 1)   # PDF % rounded ("68.00")
                      or (c.kind.startswith(("intensity:", "physical:")) and ni == ci and _sig_close(v, x, fact))):
                assigned[ci] = ni
                rounded.add(ci)
                break

    # intensity basis: XBRL is per rupee; PDF may print per ₹ crore / lakh / million (or per million USD
    # for PPP) without the denominator being detected. XBRL == PDF / 10^k is then not an error.
    basis: dict[int, tuple] = {}
    for ci, c in enumerate(row.cells):
        x, fact = xv[ci]
        if ci in assigned or not x or not c.kind.startswith("intensity:"):
            continue
        ppp = "PurchasingPowerParity" in c.concept
        order = sorted(range(len(nums)), key=lambda i: abs(i - ci))
        for ni in order:
            if ni in assigned.values():
                continue
            v, tol = conv(nums[ni], c)
            raw_x = fact.as_float()
            if ppp and raw_x and math.isclose(nums[ni].raw, raw_x, rel_tol=0.01):
                basis[ci] = (ni, "BASIS_DIFF", "PPP intensity: XBRL holds the PDF figure on the PDF's own basis")
                break
            hit = next((k for k in ((3, 5, 6, 7) if ppp else (5, 6, 7))
                        if v and (_close(v / 10 ** k, x, tol / 10 ** k) or _sig_close(v / 10 ** k, x, fact))), None)
            if hit:
                basis[ci] = (ni, "BASIS_DIFF" if ppp else "MATCH",
                             f"PDF intensity is per 10^{hit} (e.g. per ₹ crore / million USD); XBRL per unit")
                break

    # positional guess: drop lone single digits (subscripts like CO2) when there are too many numbers
    clean = [i for i, n in enumerate(nums)
             if not (len(nums) > len(row.cells) and n.dec == 0 and abs(n.raw) < 10 and "," not in n.text
                     and n.text not in ("0", "-", "–", "—") and not n.text.lower().startswith(("nil", "na", "n.a")))]
    if len(clean) < len(row.cells):
        clean = list(range(len(nums)))
    confident = len(clean) == len(row.cells)
    out = []
    for ci, c in enumerate(row.cells):
        x, fact = xv[ci]
        rec = {"row": row.key, "col": c.col, "concept": c.concept, "xbrl_value": x,
               "xbrl_raw": fact.value if fact is not None else None, "xbrl_unit": fact.unit if fact is not None else None,
               "xbrl_context": fact.context_id if fact is not None else None, "pdf_page": win.page,
               "pdf_raw": None, "pdf_value": None, "status": "", "note": row.note, "confidence": "high"}
        if ci in assigned:
            n = nums[assigned[ci]]
            v, tol = conv(n, c)
            rec.update(pdf_raw=n.text, pdf_value=v, status="MATCH")
            if ci in rounded:
                rec["note"] = (rec["note"] + "; " if rec["note"] else "") + "XBRL rounded/truncated vs PDF"
            elif abs(v - x) > tol:
                rec["note"] = (rec["note"] + "; " if rec["note"] else "") + "differs by PDF rounding (<=1 last digit)"
            out.append(rec)
            continue
        if ci in basis:
            ni, st, note = basis[ci]
            v, _ = conv(nums[ni], c)
            rec.update(pdf_raw=nums[ni].text, pdf_value=v, status=st,
                       note=(rec["note"] + "; " if rec["note"] else "") + note)
            out.append(rec)
            continue
        # 2a. XBRL holds the PDF number as printed, but PDF unit != XBRL unit
        um = None
        if x:
            for i in range(len(nums)):
                n = nums[i]
                v, tol = conv(n, c)
                f = v / n.raw if n.raw else 1.0
                xr = fact.as_float() if fact is not None else None
                xr = xr * 100 if (xr is not None and c.kind == "percent") else xr
                if n.raw and xr and abs(n.raw - xr) <= 10 ** (-n.dec) * (1 + 1e-6) \
                        and math.isclose(n.raw, xr, rel_tol=0.05) and not math.isclose(v, x, rel_tol=0.05):
                    um = (i, v, None)
                    break
        if um and c.kind in ("energy", "water", "ghg") and units.quantity_factor(c.kind, ctx) is None \
                and units.quantity_factor(c.kind, win.header, last=True) is None:
            # PDF prints no unit for this table: the XBRL figure equals the printed one -> accept XBRL's unit
            rec.update(pdf_raw=nums[um[0]].text, pdf_value=x, status="MATCH", confidence="low",
                       note=(rec["note"] + "; " if rec["note"] else "") + f"PDF states no unit; XBRL unit ({fact.unit}) assumed")
            out.append(rec)
            continue
        if um:
            rec.update(pdf_raw=nums[um[0]].text, pdf_value=um[1], status="UNIT_MISMATCH",
                       note=(rec["note"] + "; " if rec["note"] else "")
                       + f"XBRL has the PDF figure as printed ({fact.value} tagged {fact.unit}) but the PDF unit differs"
                       + f" (PDF value = {um[1]:.6g} in base units)")
            out.append(rec)
            continue
        # 2. scale error: some candidate equals XBRL / 10^k
        hit = None
        if x:
            for i in clean:
                v, _ = conv(nums[i], c)
                s = _scale_hit(x, v)
                if s and (hit is None or abs(i - ci) < abs(hit[0] - ci)):
                    hit = (i, v, s)
        if hit:
            rec.update(pdf_raw=nums[hit[0]].text, pdf_value=hit[1], status="SCALE_ERROR",
                       note=(rec["note"] + "; " if rec["note"] else "") + hit[2])
            out.append(rec)
            continue
        # 3. positional
        if ci < len(clean):
            n = nums[clean[ci]]
            v, _ = conv(n, c)
            rec.update(pdf_raw=n.text, pdf_value=v)
            if x is None:
                rec["status"] = "XBRL_MISSING"
            elif (x == 0 and v == 0) or _close(v, x, conv(n, c)[1], n.dec):   # equal after all
                rec["status"] = "MATCH"
            else:
                rec["status"] = "MISMATCH"
                rec["note"] = (rec["note"] + "; " if rec["note"] else "") + f"diff={x - v:,.6g}"
            rec["confidence"] = "high" if confident else "low"
        else:
            rec["status"] = "NOT_REPORTED" if not x else "PDF_NOT_FOUND"
            rec["pdf_page"] = None if rec["status"] == "PDF_NOT_FOUND" else win.page
        out.append(rec)
    return out


def run_section(sec: Section, facts: list[Fact], pdf_path: str) -> list[dict]:
    idx, per = index_facts(facts), periods(facts)
    blocks = section_text(page_texts(pdf_path), sec, pdf_path)
    wins_per_block = [find_windows(block, page, pos, sec) for block, page, pos in (blocks[:60] + blocks[-6:] if len(blocks) > 60 else blocks)]
    per_row = []
    for row in sec.rows:
        results = []
        for wins in wins_per_block:
            cands = wins.get(row.key, [])
            if row.occurrence:
                cands = cands[row.occurrence - 1: row.occurrence]
            results += [match_row(row, w, idx, per, sec) for w in cands]
        # prefer the occurrence that matches most cells, then fewest hard errors, then the first with numbers
        results.sort(key=lambda r: (-sum(x["status"] == "MATCH" for x in r),
                                    -sum(x["status"] in ("UNIT_MISMATCH", "SCALE_ERROR") for x in r),
                                    -sum(x["pdf_raw"] is not None for x in r)))
        per_row.append((row, results))
    # rows with no matching cell (e.g. XBRL all 0): prefer the page where the section's other rows matched,
    # not a stray label hit elsewhere in the report
    pages: dict = {}
    for _, results in per_row:
        if results:
            n = sum(x["status"] == "MATCH" for x in results[0])
            if n:
                pages[results[0][0]["pdf_page"]] = pages.get(results[0][0]["pdf_page"], 0) + n
    dom = max(pages, key=pages.get) if pages else None
    best: list[dict] = []
    for row, results in per_row:
        if not results:
            best += _not_found(row, idx, per)
            continue
        r0 = results[0]
        if dom is not None and not any(x["status"] == "MATCH" for x in r0) and r0[0]["pdf_page"] != dom:
            r0 = next((r for r in results if r[0]["pdf_page"] == dom), r0)
        best += r0
    # tag shift: an XBRL value that equals the PDF value of a *different* row (same column)
    for r in best:
        if r["status"] in ("MISMATCH", "SCALE_ERROR") and r["xbrl_value"]:
            for o in best:
                if o is not r and o["col"] == r["col"] and o["pdf_value"] and o["row"] != r["row"] \
                        and math.isclose(o["pdf_value"], r["xbrl_value"], rel_tol=0.01):
                    r["status"] = "MISTAGGED"
                    r["note"] = (r["note"] + "; " if r["note"] else "") + \
                        f"XBRL value belongs to PDF row '{o['row']}' (tag shifted)"
                    break
    for r in best:
        r["section"] = sec.name
        r["final_value"] = r["xbrl_value"] if r["status"] in ("MATCH", "PDF_NOT_FOUND", "NOT_REPORTED", "BASIS_DIFF") else r["pdf_value"]
        if r["status"] == "PDF_NOT_FOUND":
            xref = any(_XREF.search(b) and re.search(r"(?i)\brefer", b) for b, _, _ in blocks[:60])
            r["note"] = (r["note"] + "; " if r["note"] else "") + (
                "scanned/image PDF (no text layer): cannot verify; using XBRL" if is_scanned(pdf_path)
                else "PDF cross-refers to another document (e.g. 'refer page N'); using XBRL" if xref
                else "review manually; using XBRL")
    if sec.post:
        sec.post(best, pdf_path)
    return best


def _not_found(row, idx, per):
    out = []
    for c in row.cells:
        x, f = xbrl_value(idx, per, c)
        out.append({"row": row.key, "col": c.col, "concept": c.concept, "xbrl_value": x,
                    "xbrl_raw": f.value if f is not None else None, "xbrl_unit": f.unit if f is not None else None,
                    "xbrl_context": f.context_id if f is not None else None, "pdf_page": None, "pdf_raw": None,
                    "pdf_value": None, "status": "NOT_REPORTED" if not x else "PDF_NOT_FOUND",
                    "note": row.note, "confidence": "high"})
    return out
