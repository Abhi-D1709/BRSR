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
# Sub-rows some companies add under "Employees other than BoD and KMP" (use the Total line)
TOTAL_LINE = re.compile(r"^\s*total\b", re.I)
ROWS = {
    "BoD": re.compile(r"board\s+of\s+directors|^\s*bod\b", re.I),
    "KMP": re.compile(r"key\s+manag\w*\s+person\w*|^\s*kmp\b", re.I),
    "Employees": re.compile(r"employees\W*(?:\(\w{1,2}\)\W*)?other(?:\s+than)?\b", re.I),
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
    if "otherthan" in s:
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


# Exact concepts used in NSE BRSR XBRL (verified on INFY FY2025-26 filing)
CONCEPTS = {
    "NumberOfBoardOfDirectorsForRemunerationOrSalaryOrWages": ("BoD", "Number"),
    "MedianOfRemunerationOrSalaryOrWagesOfBoardOfDirectors": ("BoD", "Median"),
    "NumberOfKeyManagerialPersonnelForRemunerationOrSalaryOrWages": ("KMP", "Number"),
    "MedianOfRemunerationOrSalaryOrWagesOfKeyManagerialPersonnel": ("KMP", "Median"),
    "NumberOfEmployeesOtherThanBodAndKMPForRemunerationOrSalaryOrWages": ("Employees", "Number"),
    "MedianOfRemunerationOrSalaryOrWagesOfEmployeesOtherThanBodAndKMP": ("Employees", "Median"),
    "NumberOfWorkersForRemunerationOrSalaryOrWages": ("Workers", "Number"),
    "MedianOfRemunerationOrSalaryOrWagesOfWorkers": ("Workers", "Median"),
}
FEMALE_WAGES_CONCEPT = "PercentageOfGrossWagesPaidToFemaleToTotalWagesPaid"
GENDER_MEMBERS = {"MaleMember": "Male", "FemaleMember": "Female"}


def classify_fact(f: Fact):
    """Map an XBRL fact to a (row, gender, measure) key, or None."""
    if f.concept == FEMALE_WAGES_CONCEPT:
        return FEMALE_WAGES_KEY
    if f.concept in CONCEPTS:
        gender = GENDER_MEMBERS.get(f.dims.get("GenderAxis"))
        row, measure = CONCEPTS[f.concept]
        return (row, gender, measure) if gender else None
    return _classify_by_keywords(f)


def _classify_by_keywords(f: Fact):
    """Fallback for filings using other tag names (e.g. older taxonomy versions)."""
    sig = f.signature
    if "grosswages" in sig and "percent" in sig and "female" in sig:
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
    exact = any(f.concept in CONCEPTS for f in facts)
    out = {}
    for f in facts:
        if f.period_end != end:
            continue
        key = classify_fact(f) if exact else _classify_by_keywords(f)
        if exact and f.concept not in CONCEPTS and f.concept != FEMALE_WAGES_CONCEPT:
            continue
        if key and key not in out:
            out[key] = f
    return out
