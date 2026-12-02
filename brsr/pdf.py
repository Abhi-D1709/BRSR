"""Locate and parse a BRSR table in the PDF (the source of truth)."""
from __future__ import annotations

import pdfplumber

from .units import detect_header_scale, parse_number


def find_pages(pdf, hint) -> list[int]:
    return [i for i, p in enumerate(pdf.pages) if hint.search(p.extract_text() or "")]


def _row_values(cells, default_scale):
    vals = []
    for c in cells:
        n = parse_number(c, default_scale)
        if n is not None:
            vals.append((n, str(c).strip()))
    return vals


def extract_rows(path: str, section) -> dict:
    """Return {(row, gender, measure): {"value", "raw", "page", "scale", "decimals"}}.

    Tries pdfplumber tables first, falls back to text lines. Only the first
    matching row per label is used (current year appears before previous year).
    """
    out: dict = {}
    with pdfplumber.open(path) as pdf:
        pages = find_pages(pdf, section.PAGE_HINT)
        # include the following page: tables often split across pages
        pages = sorted({q for p in pages for q in (p, p + 1) if q < len(pdf.pages)})
        for pno in pages:
            page = pdf.pages[pno]
            for tbl in page.find_tables():
                x0, top, x1, bottom = tbl.bbox
                ctx = page.crop((0, max(0, top - 90), page.width, bottom)).extract_text() or ""
                if not section.PAGE_HINT.search(ctx) and not out:
                    continue
                scale = detect_header_scale(ctx)
                for row in tbl.extract():
                    _consume(out, section, [c or "" for c in row], scale, pno)
            # text fallback for rows not yet found
            text = page.extract_text() or ""
            scale = detect_header_scale(text)
            for line in text.splitlines():
                _consume(out, section, None, scale, pno, line=line)
            _female_wages(out, section, text, pno)
    return out


def _consume(out, section, cells, scale, pno, line=None):
    label = cells[0] if cells else line
    for key in getattr(section, "MATCH_ORDER", section.ROWS):
        rx = section.ROWS[key]
        if not rx.search(label or ""):
            continue
        if any(k[0] == key for k in out):
            return
        if cells:
            rest = cells[1:]
        else:
            m = rx.search(line)
            # strip label (and any trailing parenthetical like "(BoD)")
            tail = line[m.end():]
            tail = tail.split(")", 1)[1] if tail.lstrip().startswith("(") and ")" in tail else tail
            rest = tail.split()
            # re-join tokens like "1.25 Cr" / "45 lakh"
            joined = []
            for tok in rest:
                if joined and parse_number(tok) is None:
                    joined[-1] += " " + tok
                else:
                    joined.append(tok)
            rest = joined
        vals = _row_values(rest, scale)
        if len(vals) < len(section.PDF_COLUMNS):
            return
        for (g, meas), ((v, raw, sc, dec), txt) in zip(section.PDF_COLUMNS, vals):
            if meas == "Number":
                v, sc = raw, 1.0  # head-counts are never scaled
            out[(key, g, meas)] = {"value": v, "raw": txt, "page": pno + 1, "scale": sc, "decimals": dec}
        return


def _female_wages(out, section, text, pno):
    if section.FEMALE_WAGES_KEY in out or not hasattr(section, "FEMALE_WAGES_RE"):
        return
    m = section.FEMALE_WAGES_RE.search(text)
    if not m:
        return
    window = text[m.end(): m.end() + 400]
    # first number that looks like a percentage (skip FY years like 2024-25)
    for tok in window.replace("%", " % ").split():
        n = parse_number(tok)
        if n and not (1900 < n[1] < 2100) and 0 <= n[1] <= 100:
            out[section.FEMALE_WAGES_KEY] = {"value": n[1], "raw": tok, "page": pno + 1, "scale": 1.0, "decimals": n[3]}
            return
