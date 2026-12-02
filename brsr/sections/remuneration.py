"""Principle 5, Essential Indicator 3: Details of remuneration/salary/wages.

Table (3a):            | Male: Number | Male: Median | Female: Number | Female: Median
  Board of Directors   |
  Key Managerial Pers. |
  Employees other than BoD and KMP
  Workers
Plus (3b): Gross wages paid to females as % of total wages.
"""
from __future__ import annotations

import re

from ..xbrl import Fact, current_period_end

NAME = "remuneration"
TITLE = "Details of Remuneration/Salary/Wages (P5 EI-3)"

# Row key -> regex to recognise the row label in the PDF.
ROWS = {
    "BoD": re.compile(r"board\s+of\s+directors|\bbod\b", re.I),
    "KMP": re.compile(r"key\s+manag\w*\s+person\w*|\bkmp\b", re.I),
    "Employees": re.compile(r"employees\s+other\s+than", re.I),
    "Workers": re.compile(r"^\s*workers?\b", re.I),
}
# Most specific label first ("Employees other than BoD and KMP" contains "BoD")
MATCH_ORDER = ("Employees", "Workers", "KMP", "BoD")
GENDERS = ("Male", "Female")
MEASURES = ("Number", "Median")   # Median is monetary (INR)
# PDF column order in the prescribed SEBI format
PDF_COLUMNS = [("Male", "Number"), ("Male", "Median"), ("Female", "Number"), ("Female", "Median")]
FEMALE_WAGES_KEY = ("GrossWagesFemale", "-", "Percent")

PAGE_HINT = re.compile(r"median\s+remuneration|remuneration\s*/\s*salary\s*/\s*wages", re.I)
FEMALE_WAGES_RE = re.compile(r"gross\s+wages\s+paid\s+to\s+females", re.I)


def _category(sig: str) -> str | None:
    s = sig.replace("_", "").replace(" ", "")
    if "otherthan" in s and "worker" not in s.split("otherthan")[0]:
        return "Employees"
    if "worker" in s:
        return "Workers"
    if "keymanagerial" in s or "kmp" in s:
        return "KMP"
    if "board" in s or "director" in s:
        return "BoD"
    return None


def _gender(sig: str) -> str | None:
    if "female" in sig or "women" in sig:
        return "Female"
    if "male" in sig or "men" in sig.split():
        return "Male"
    return None


def classify_fact(f: Fact):
    """Map an XBRL fact to a (row, gender, measure) key, or None."""
    sig = f.signature
    if "grosswages" in sig.replace(" ", "") and "female" in sig:
        return FEMALE_WAGES_KEY
    if not ("remuneration" in sig or "salary" in sig or "wage" in sig):
        return None
    if "median" in f.concept.lower():
        measure = "Median"
    elif "number" in f.concept.lower():
        measure = "Number"
    else:
        return None
    row, gender = _category(sig), _gender(sig)
    if row and gender:
        return (row, gender, measure)
    return None


def extract_xbrl(facts: list[Fact]) -> dict:
    """Return {key: Fact} for the current reporting period."""
    end = current_period_end(facts)
    out = {}
    for f in facts:
        if f.period_end != end:
            continue
        key = classify_fact(f)
        if key and key not in out:
            out[key] = f
    return out
