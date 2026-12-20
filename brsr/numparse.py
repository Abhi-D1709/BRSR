"""Number parsing for PDF-extracted cells/lines (ported from commit 99e9ba3 brsr/units.py + engine.numbers).

Handles Indian grouping (12,34,567), brackets = negative, Nil/-/NA = 0, trailing footnote markers
("11,483 (3)", superscripts), inline units ("1.25 Cr", "45.6 lakh") and header scale declarations ("in crore").
Pure stdlib: no pandas, no docling.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SCALES = {
    "crore": 1e7, "crores": 1e7, "cr": 1e7,
    "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5,
    "million": 1e6, "mn": 1e6, "mio": 1e6,
    "billion": 1e9, "bn": 1e9,
    "thousand": 1e3, "thousands": 1e3,
}
_UNIT_RE = r"(crores?|cr\.?|lakhs?|lacs?|lac|million|mn|billion|bn|thousands?)"
NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?|-?\.\d+")
INLINE_UNIT_RE = re.compile(r"(" + NUM_RE.pattern + r")\s*" + _UNIT_RE + r"(?![a-z])", re.I)
HEADER_UNIT_RE = re.compile(r"(?:\bin|₹|`|\brs\.?|\binr|\bamount|\()\s*(?:in\s*)?(?:(?:₹|`|inr|rs\.?)\s*)?" + _UNIT_RE + r"(?![a-z])", re.I)
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
# footnote markers: (1) (a) (*) (KMP); bare * # ^ @
_MARKERS = re.compile(r"\(\s*(?:\d{1,2}|[a-z]|[ivx]{1,4}|\*+|[A-Za-z]{2,5})\s*\)|[*#^@]+")
_YEAR = re.compile(r"^\W*(?:fy)?\s*(?:(?:19|20)\d\d(?:\s*-\s*\d{2,4})?|\d{2}\s*-\s*\d{2})\W*$", re.I)
_XREF = re.compile(r"(?i)\b(?:pages?|pg\.?|annexure|schedule|note|section|gri|principle|q\.?)\s*[-–:#]?\s*[\w.]*\d+(?:\s*(?:to|-|–|&|and)\s*\d+)*")
_NILRE = re.compile(r"(nil|none|n\.?a\.?|not\s+applicable|-+|–|—|0)", re.I)


def scale_of(word: str | None) -> float:
    if not word:
        return 1.0
    return SCALES.get(word.lower().rstrip(".").strip(), 1.0)


def detect_header_scale(text: str) -> float:
    """'₹ in crore' / '(in lakh)' / 'Rs. million' style declarations -> scale (1.0 if none)."""
    m = HEADER_UNIT_RE.search(text or "")
    return scale_of(m.group(1)) if m else 1.0


def strip_footnotes(s: str) -> str:
    s = s.translate(_SUP)
    # a marker directly after a number: "11,483 (3)" / "5*"; bracketed numbers on their own stay negative
    s = re.sub(r"(?<=\d)\s*\(\s*(?:\d{1,2}|[a-z]|[ivx]{1,4}|\*+)\s*\)\s*$", "", s.strip())
    return s


def parse_number(cell: str | None, default_scale: float = 1.0):
    """Return (value_in_base_units, raw_number, scale, decimals_in_text) or None."""
    if cell is None:
        return None
    s = str(cell).replace("\n", " ").strip()
    s = re.sub(r"(?<![\w,.])[`₹]\s*(?=\d)", "", s)
    s = strip_footnotes(s)
    if not s:
        return None
    if _NILRE.fullmatch(s) and s != "0":
        return (0.0, 0.0, default_scale, 0)
    m = INLINE_UNIT_RE.search(s)
    if m:
        num, scale = m.group(1), scale_of(m.group(2))
    else:
        m2 = NUM_RE.search(s)
        if not m2:
            return None
        num, scale = m2.group(0), default_scale
    neg = s.startswith("(") and s.rstrip().endswith(")")
    raw = float(num.replace(",", ""))
    if neg:
        raw = -raw
    dec = len(num.split(".", 1)[1]) if "." in num else 0
    return (raw * scale, raw, scale, dec)


@dataclass
class Num:
    raw: float
    dec: int
    inline_scale: float | None
    text: str


def numbers(text: str, keep_years: bool = False) -> list[Num]:
    """All numbers in a cell/line. Footnote markers, page cross-references, years and list numbering dropped."""
    text = (text or "").translate(_SUP)
    text = _XREF.sub(" ", text)
    text = re.sub(r"(?<![\w,.])[`₹DHIJR](?=\d)", "", text)
    text = re.sub(r"(?<=\d)\s*\(\s*(?:\d{1,2}|[a-z]|[ivx]{1,4}|\*+)\s*\)(?=\s|$)", " ", text)  # "11,483 (3)"
    toks = [t.strip("~,;:") for t in _MARKERS.sub(" ", text).replace("%", " ").split()]
    joined: list[str] = []
    for t in toks:
        if joined and re.fullmatch(r"(?i)(cr|crores?|lakhs?|lacs?|mn|million)\.?", t) and NUM_RE.fullmatch(joined[-1]):
            joined[-1] += " " + t
        else:
            joined.append(t)
    out = []
    for t in joined:
        t = t.strip("~,;:")
        if not t:
            continue
        is_year = _YEAR.match(t) and not (keep_years and re.fullmatch(r"\d{4}", t) and not 2019 <= int(t) <= 2027)
        if is_year or re.fullmatch(r"\d{1,2}\.|\d+(?:st|nd|rd|th)|\d{1,3}[A-Za-z]{3,}\S*", t, re.I):
            continue
        if not re.search(r"\d", t) and not _NILRE.fullmatch(t):
            continue
        if _NILRE.fullmatch(t) and t != "0":
            continue  # bare dashes/NA in running text are not values; table cells use parse_number
        p = parse_number(t)
        if p is None:
            continue
        _, raw, sc, dec = p
        out.append(Num(raw, dec, sc if INLINE_UNIT_RE.search(t) else None, t))
    return out


def sig_digits(x: float) -> int:
    """Significant digits of a float, ignoring trailing zeros (87332 -> 5, 1200000 -> 2)."""
    s = f"{abs(x):.10g}".replace(".", "").lstrip("0")
    if "e" in s:
        s = s.split("e")[0]
    return len(s.rstrip("0")) if s else 0
