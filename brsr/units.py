"""Number parsing and Indian unit handling (lakh / crore / million)."""
from __future__ import annotations

import re

SCALES = {
    "crore": 1e7, "crores": 1e7, "cr": 1e7,
    "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "lakh(s)": 1e5,
    "million": 1e6, "mn": 1e6, "mio": 1e6,
    "billion": 1e9, "bn": 1e9,
    "thousand": 1e3, "thousands": 1e3, "k": 1e3,
}
_UNIT_RE = r"(crores?|cr\.?|lakhs?|lacs?|lac|million|mn|billion|bn|thousands?)"
NUM_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?|-?\.\d+")
INLINE_UNIT_RE = re.compile(r"(" + NUM_RE.pattern + r")\s*" + _UNIT_RE + r"(?![a-z])", re.I)
HEADER_UNIT_RE = re.compile(r"(?:\bin|₹|`|\brs\.?|\binr|\bamount|\()\s*(?:in\s*)?" + _UNIT_RE + r"(?![a-z])", re.I)


def scale_of(word: str | None) -> float:
    if not word:
        return 1.0
    return SCALES.get(word.lower().rstrip(".").strip(), 1.0)


def parse_number(cell: str | None, default_scale: float = 1.0):
    """Return (value_in_base_units, raw_number, scale, decimals_in_text) or None.

    Handles '12,34,567', '₹ 1.25 Cr', '45.6 lakh', '(1,234)', 'Nil', '-'.
    """
    if cell is None:
        return None
    s = str(cell).replace("\n", " ").strip()
    if not s:
        return None
    if re.fullmatch(r"(nil|none|n\.?a\.?|not\s+applicable|-+|–|—|0)", s, re.I):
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


def detect_header_scale(text: str) -> float:
    """Find 'in lakhs' / '₹ in crore' style declarations in nearby text."""
    m = HEADER_UNIT_RE.search(text or "")
    return scale_of(m.group(1)) if m else 1.0
