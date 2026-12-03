"""Number parsing and Indian unit handling (lakh / crore / million)."""
from __future__ import annotations

import re

SCALES = {
    "crore": 1e7, "crores": 1e7, "cr": 1e7, "cr.": 1e7,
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


# Physical-quantity units -> factor to the XBRL base unit (GJ, kl, tCO2e)
QUANTITY_UNITS = {
    "energy": [  # base GJ
        (r"(?:million|mn)\s+(?:GJ\b|giga\s*joules?)", 1e6), (r"(?:['‘’]\s*000|thousand)\s+(?:GJ\b|giga\s*joules?)", 1e3), (r"\bPJ\b|peta\s*joules?", 1e6), (r"\bTJ\b|tera\s*joules?", 1e3), (r"\bGJ\b|giga\s*joules?", 1.0),
        (r"\bMJ\b|mega\s*joules?", 1e-3), (r"\bkJ\b|kilo\s*joules?", 1e-6), (r"\bGWh\b", 3600.0), (r"\bMWh\b", 3.6), (r"\bkWh\b", 0.0036),
    ],
    "water": [  # base kilolitres
        (r"million\s+kilo\s*-?\s*lit\w*|million\s+kl\b|\bmn\s*kl\b|(?:million|mn)\s+(?:cubic\s+met\w*|m3\b|m³)", 1e6),
        (r"kilo\s*-?\s*lit(?:re|er)s?|\bkl\b|\bm3\b|m³|cubic\s+met", 1.0),
        (r"million\s+lit(?:re|er)s?|mega\s*lit(?:re|er)s?|\bML\b|\bmn\.?\s*l\b|\bmn\.?\s*lit", 1e3),
        (r"(?:['‘’]\s*000|thousand)\s+(?:kl\b|kilo\s*-?\s*lit\w*|m3\b|m³|cubic\s+met)", 1e3),
        (r"\blit(?:re|er)s\b|\(\s*[lI]\s*/\s*(?:rupee|₹|inr|usd)", 1e-3),
    ],
    "ghg": [  # base tonnes CO2e
        (r"\bkt\s*co|kilo\s*-?\s*tonnes?|thousand\s+(?:metric\s+)?tonnes|['‘’]\s*000\s*t", 1e3),
        (r"(?:million|mn)\s+(?:metric\s+)?(?:tonnes|t\s*co)", 1e6),
        (r"\bkg\s*co", 1e-3),
        (r"tco|tonnes?|\bmt\b", 1.0),
    ],
}


def quantity_factor(kind: str, text: str, last: bool = False) -> float | None:
    """First (or, for headers, last/nearest) unit of `kind` in text -> factor to base unit, or None."""
    best = None
    for rx, f in QUANTITY_UNITS.get(kind, []):
        ms = list(re.finditer(rx, text or "", re.I))
        if not ms:
            continue
        m = ms[-1] if last else ms[0]
        # first: earliest start wins; last: latest end wins, ties -> longer match ("million GJ" over "GJ")
        key = (m.end(), m.end() - m.start()) if last else (-m.start(), m.end() - m.start())
        if best is None or key > best[0]:
            best = (key, f)
    return best[1] if best else None


def per_denominator(text: str) -> float:
    """'per ₹ crore' / '/crore' style denominators in intensity labels -> divisor to per-rupee."""
    m = re.search(r"(?:per|/)\s*(?:₹|`|\$|rs\.?|inr|usd|[IJRH](?=\s))?\s*(crores?|cr|lakhs?|lacs?|million|mn)\b", text or "", re.I)
    return scale_of(m.group(1)) if m else 1.0


# XBRL unit measure (numerator) -> factor to base unit. Denominators (/INR) are per rupee already.
# NOTE: "MtCO2e" is used by most NSE filers for *metric* tonnes (e.g. Infosys 11,483), so factor 1.
XBRL_UNITS = {
    "gj": 1.0, "mj": 1e-3, "kj": 1e-6, "tj": 1e3, "pj": 1e6, "kwh": 0.0036, "mwh": 3.6, "gwh": 3600.0,
    "kl": 1.0, "kilolitre": 1.0, "kiloliter": 1.0, "m3": 1.0, "ml": 1e3, "megalitre": 1e3, "litre": 1e-3,
    "tco2e": 1.0, "mtco2e": 1.0, "ktco2e": 1e3,
    "inr": 1.0, "pure": 1.0, "kg": 1e-3, "mt": 1.0, "tonne": 1.0,
}


def xbrl_unit_factor(unit: str | None) -> float | None:
    """Factor for the numerator of an XBRL unit like 'TJ', 'TJ/INR', 'ktCO2e/INR'. None if unknown."""
    if not unit:
        return 1.0
    num = unit.split("/")[0].strip().lower()
    return XBRL_UNITS.get(num)
