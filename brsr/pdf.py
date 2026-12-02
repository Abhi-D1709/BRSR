"""Locate and parse a BRSR table in the PDF (the source of truth)."""
from __future__ import annotations

import re

import pdfplumber

from .units import detect_header_scale, parse_number

# footnote / abbreviation markers: (1) (a) (*) (KMP) (BoD) and bare * or #
_MARKERS = re.compile(r"\(\s*(?:\d{1,2}|[a-z]|\*+|[A-Za-z]{2,5})\s*\)|[*#^]+")


def _values(tail: str, scale: float) -> list:
    tokens = _MARKERS.sub(" ", tail).split()
    joined: list[str] = []
    for tok in tokens:  # re-attach unit words: "1.25 Cr", "45 lakh"
        if joined and parse_number(tok) is None and parse_number(joined[-1] + " " + tok) not in (None,) \
                and re.match(r"(?i)(cr|crores?|lakhs?|lacs?|mn|million)\.?$", tok):
            joined[-1] += " " + tok
        else:
            joined.append(tok)
    out = []
    for tok in joined:
        n = parse_number(tok, scale)
        if n is not None:
            out.append((n, tok))
    return out


def _label_key(section, line: str):
    for key in getattr(section, "MATCH_ORDER", section.ROWS):
        m = section.ROWS[key].search(line)
        if m:
            return key, m
    return None, None


def _parse_lines(out, section, lines, scale, pno):
    for i, line in enumerate(lines):
        key, m = _label_key(section, line)
        if not key or any(k[0] == key for k in out if k[1] != "-"):
            continue
        tail = line[m.end():]
        # breakdown rows (Junior/Middle/Senior/Total): use the Total line
        tl = getattr(section, "TOTAL_LINE", None)
        if tl:
            for nxt in lines[i + 1:i + 8]:
                if _label_key(section, nxt)[0]:
                    break
                if tl.search(nxt):
                    tail = tl.sub("", nxt, count=1)
                    break
        vals = _values(tail, scale)
        if len(vals) < len(section.PDF_COLUMNS):
            continue
        for (g, meas), ((v, raw, sc, dec), txt) in zip(section.PDF_COLUMNS, vals):
            if meas == "Number":
                v, sc, dec = raw, 1.0, 0  # head-counts are never scaled
            out[(key, g, meas)] = {"value": v, "raw": txt, "page": pno + 1, "scale": sc, "decimals": dec}


def _female_wages(out, section, text, pno):
    if section.FEMALE_WAGES_KEY in out or not hasattr(section, "FEMALE_WAGES_RE"):
        return
    for m in section.FEMALE_WAGES_RE.finditer(text):
        # value may wrap onto the next lines
        window = " ".join(text[m.end():].split("\n")[:3])
        for tok in _MARKERS.sub(" ", window).replace("%", " ").split():
            n = parse_number(tok)
            if n and not (1900 < n[1] < 2100) and 0 <= n[1] <= 100:
                out[section.FEMALE_WAGES_KEY] = {"value": n[1], "raw": tok, "page": pno + 1,
                                                 "scale": 1.0, "decimals": n[3]}
                return


def extract_rows(path: str, section) -> dict:
    """Return {(row, gender, measure): {"value", "raw", "page", "scale", "decimals"}}.

    Uses only text after the section heading; continues onto the next page.
    Current year comes first in BRSR tables, so the first hit per row wins.
    """
    out: dict = {}
    with pdfplumber.open(path) as pdf:
        hits = [i for i, p in enumerate(pdf.pages) if section.PAGE_HINT.search(p.extract_text() or "")]
        for start in hits[:3]:
            scale = None
            for pno in (start, start + 1):
                if pno >= len(pdf.pages):
                    break
                page = pdf.pages[pno]
                text = page.extract_text() or ""
                m = section.PAGE_HINT.search(text)
                hint_top = 0
                if pno == start and m:
                    if scale is None:
                        scale = detect_header_scale(text[max(0, m.start() - 300): m.start() + 1500])
                    text = text[m.start():]
                    hits_pos = page.search(section.PAGE_HINT.pattern, regex=True, case=False)
                    hint_top = hits_pos[0]["top"] if hits_pos else 0
                if scale is None:
                    scale = detect_header_scale(text[:1500])
                # only tables below the section heading
                table_lines = ["  ".join(c for c in row if c)
                               for t in page.find_tables() if t.bbox[1] >= hint_top - 5
                               for row in t.extract()]
                _parse_lines(out, section, table_lines, scale, pno)
                _parse_lines(out, section, text.splitlines(), scale, pno)
                _female_wages(out, section, text, pno)
            if len(out) >= len(section.ROWS) * len(section.PDF_COLUMNS):
                break
    return out
