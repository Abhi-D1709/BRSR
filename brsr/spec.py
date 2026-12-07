"""Declarative section specs: a section is rows; a row is a PDF label + XBRL cells in PDF column order."""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

# Cell kinds: count | money | percent | energy | water | ghg | number
#             intensity:<energy|water|ghg>  (per rupee or per physical output)


@dataclass(frozen=True)
class Cell:
    col: str
    concept: str
    kind: str
    period: str = "current"           # current | previous
    dims: tuple = ()                   # ((axis, member), ...)


@dataclass(frozen=True)
class Row:
    key: str
    label: str                         # regex, case-insensitive
    cells: tuple
    total_line: bool = False           # use a following "Total" sub-row if present
    occurrence: int | None = None      # force the n-th label hit (1-based) — set via overrides
    exclude: str | None = None         # reject the label if the row's text block matches this
    note: str = ""
    before: str | None = None          # label must come before the first match of this regex (end of table)
    after: str | None = None           # label must come after a match of this regex (start of sub-table)

    @property
    def rx(self):
        return re.compile(self.label, re.I)


@dataclass(frozen=True)
class Section:
    name: str
    title: str
    hint: str                          # regex locating the section in the PDF
    rows: tuple
    unit_kind: str | None = None       # header unit to detect: money | energy | water | ghg
    end: str = r"^\s*(?:\d{1,2}\.|Q\.?\s*\d{1,2})\s+[A-Z]"   # text marking the next question
    max_lines: int = 160
    post: object = None                # optional callable(records) run after matching (e.g. table arithmetic checks)

    def with_overrides(self, ov: dict) -> "Section":
        rows = []
        for r in self.rows:
            o = ov.get("rows", {}).get(r.key)
            kw = {k: v for k, v in (o or {}).items() if k in ("label", "occurrence", "note", "total_line", "exclude", "before", "after")}
            if o:
                kw["note"] = "[override] " + kw.get("note", "company-specific layout rule")
            rows.append(replace(r, **kw))
        return replace(self, rows=tuple(rows))


# Gap inside a wrapped label: may span lines but not run into a line starting a new row or a note
GAP = r"(?:(?!\n\s*(?:total|note)\b)[\s\S]){0,160}?"


def two_years(key, label, concept, kind, **kw) -> Row:
    """Standard BRSR row: current FY then previous FY."""
    return Row(key, label, (Cell("current", concept, kind), Cell("previous", concept, kind, "previous")), **kw)
