"""Match XBRL numeric facts against PDF cells (data/pdfcells) -> status per fact. Pure pandas/numpy.

Statuses: MATCH, SCALE_ERROR, NOT_FOUND, AMBIGUOUS, NO_PDF. XBRL facts are never modified.
"""
from __future__ import annotations

import json
import math
import os
import re

import numpy as np
import pandas as pd

from . import numparse as npz

OUT_COLS = ["symbol", "concept", "dims", "period", "unit", "xbrl_value", "xbrl_num", "pdf_value", "pdf_raw",
            "page", "status", "ratio", "note"]
NUMERIC_TYPES = {"decimal", "percent", "integer", "monetary"}
SKIP_CONCEPT = re.compile(r"ScripCode|Pin ?code|Telephone|Phone|Mobile|CIN\b|^NSESymbol|MSEISymbol|ISIN", re.I)
SCALE_FACTORS = [1e3, 1e5, 1e6, 1e7]
STOP = set("the of and in for to a an on by at with as is are or from total number no per other which have been".split())
_layout = None


def layout() -> dict:
    global _layout
    if _layout is None:
        p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "taxonomy", "layout.json")
        try:
            _layout = json.load(open(p, encoding="utf-8"))
        except OSError:
            _layout = {"labels": {}, "types": {}}
    return _layout


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", (s or "").lower()) if w not in STOP}


def concept_label(concept: str) -> str:
    lab = layout()["labels"].get(concept) or {}
    return lab.get("label") or re.sub(r"(?<=[a-z])(?=[A-Z])", " ", concept)


def fact_words(concept: str, dims: str) -> set[str]:
    w = _words(concept_label(concept))
    try:
        for ax, mem in json.loads(dims or "{}").items():
            w |= _words(concept_label(mem))
    except (ValueError, AttributeError):
        pass
    return w


def year_regex(fy: str) -> tuple[re.Pattern, re.Pattern]:
    a = int(fy[:4]); b = a + 1
    def pat(y0, y1):
        return re.compile(rf"{y0}\s*[-–/]\s*(?:20)?{y1 % 100:02d}|fy\s*'?\s*(?:20)?{y1 % 100:02d}\b|fiscal\s*(?:year\s*)?(?:20)?{y1 % 100:02d}\b"
                          rf"|march\s*(?:31,?\s*)?{y1}|\b{y1}\b(?!\s*[-–/]\s*\d)", re.I)
    cur = pat(a, b)
    prev = pat(a - 1, a)
    return cur, prev


def is_numeric_fact(concept: str, value: str, unit) -> float | None:
    t = layout()["types"].get(concept)
    if t in ("boolean", "date", "textblock"):
        return None
    if t not in NUMERIC_TYPES and not unit:      # taxonomy types some numeric facts as "text"; a unit marks them numeric
        return None
    if unit == "pure" and t not in NUMERIC_TYPES:
        return None
    if SKIP_CONCEPT.search(concept):
        return None
    try:
        x = float(str(value).replace(",", ""))
    except ValueError:
        return None
    if math.isnan(x) or math.isinf(x):
        return None
    if "Year" in concept and float(x).is_integer() and 1900 <= x <= 2100:
        return None
    return x


class Cells:
    """Candidate numbers of one filing as numpy arrays."""

    def __init__(self, df: pd.DataFrame):
        recs = []
        for r in df.itertuples(index=False):
            text, src = str(r.text), r.source
            if src == "table" and r.row == -1:
                continue                      # header cells only provide context
            ctx = f"{r.row_label} {r.col_header} {text}" if src == "table" else text
            hs = npz.detect_header_scale(ctx)
            if src == "table":
                p = npz.parse_number(text) if npz._NILRE.fullmatch(text.strip()) else None
                nums = [npz.Num(p[1], p[3], None, text)] if p else npz.numbers(text, keep_years=True)
            else:
                nums = npz.numbers(text, keep_years=True)
            for n in nums:
                s = n.inline_scale or hs
                recs.append((n.raw, n.raw * s, s, n.dec, int(r.page), src, str(r.row_label), str(r.col_header),
                             text, ctx, int(r.table)))
        # a bare text line repeating a table cell (same page, same printed number) adds no context: drop it
        tk = {(r[4], r[0], r[3]) for r in recs if r[5] == "table"}
        recs = [r for r in recs if not (r[5] == "text" and (r[4], r[0], r[3]) in tk)]
        cols = ["raw", "true", "scale", "dec", "page", "source", "row_label", "col_header", "text", "ctx", "table"]
        self.df = pd.DataFrame(recs, columns=cols)
        d = self.df
        self.true = d["true"].to_numpy(float)
        self.raw = d["raw"].to_numpy(float)
        self.scale = d["scale"].to_numpy(float)
        self.tol = 0.5 * 10.0 ** (-d["dec"].to_numpy(float)) * self.scale
        scaled = self.scale != 1.0
        self.tol = np.where(scaled, np.maximum(self.tol, 2e-4 * np.abs(self.true)), self.tol)
        self.words = [_words(c) for c in (d["row_label"] + " " + d["col_header"] + " " + np.where(d["source"] == "text", d["text"], ""))]

    def __len__(self):
        return len(self.df)


def _score(cells: Cells, idx: np.ndarray, fw: set[str], period: str, cur: re.Pattern, prev: re.Pattern):
    best, best_s = None, None
    for i in idx:
        lw = len(fw & cells.words[i])
        ch = str(cells.df.at[i, "col_header"])
        ps = 0
        if ch:
            c, p = bool(cur.search(ch)), bool(prev.search(ch))
            if period == "CY":
                ps = 1 if c and not p else (-1 if p and not c else 0)
            elif period == "PY":
                ps = 1 if p and not c else (-1 if c and not p else 0)
        s = (ps, lw, -int(cells.df.at[i, "page"]))
        if best_s is None or s > best_s:
            best, best_s = i, s
    return best, best_s


def _distinct_locations(cells: Cells, idx: np.ndarray) -> int:
    """Count printed locations, not cells: two readers of the same PDF cell give duplicate rows."""
    d = cells.df.iloc[idx]
    return len(set(zip(d["page"], d["row_label"].str.strip().str.lower(), d["text"])))


def _near(cells: Cells, target: float, tol_extra: float = 0.0) -> np.ndarray:
    return np.nonzero(np.abs(cells.true - target) <= cells.tol + tol_extra)[0]


def verify_fact(cells: Cells, x: float, concept: str, dims: str, period: str, unit: str, fw: set[str],
                cur: re.Pattern, prev: re.Pattern) -> dict:
    ctype = layout()["types"].get(concept)
    per_inr = bool(unit) and "/" in str(unit)
    targets = [(x, 1.0, "")]
    if ctype == "percent" or (unit == "pure" and 0 <= abs(x) <= 1.0 and ctype != "integer"):
        targets.append((x * 100, 100.0, "x100 (percent)"))
    if per_inr:
        targets += [(x * 1e7, 1.0, "per crore"), (x * 1e6, 1.0, "per million"), (x * 1e5, 1.0, "per lakh")]
    res = {"status": "NOT_FOUND", "pdf_value": np.nan, "pdf_raw": "", "page": np.nan, "ratio": np.nan, "note": ""}
    if len(cells) == 0:
        return res
    small = float(x).is_integer() and abs(x) <= 10
    for tv, mult, note in targets:
        idx = _near(cells, tv)
        # unit-agnostic exact on printed value when table states a unit but XBRL is not monetary
        if len(idx) == 0 and unit != "INR":
            idx = np.nonzero((np.abs(cells.raw - tv) <= cells.tol / cells.scale) & (cells.scale != 1.0))[0]
            if len(idx):
                note = (note + " " if note else "") + "unit ignored (non-monetary)"
        if len(idx):
            i, sc = _score(cells, idx, fw, period, cur, prev)
            r = cells.df.loc[i]
            n_hits = _distinct_locations(cells, idx)
            st, nt = "MATCH", note
            if r["scale"] != 1.0 and nt != "per crore":
                nt = (nt + "; " if nt else "") + f"unit: {_unit_name(r['scale'])}"
            lowprec = npz.sig_digits(r["raw"]) <= 1 and not small
            if small or lowprec or (n_hits >= 5 and sc[1] < 2 and npz.sig_digits(x) <= 3):
                st = "AMBIGUOUS"
                nt = (nt + "; " if nt else "") + ("small integer" if small else "low precision" if lowprec else f"{n_hits} equal cells")
            return dict(status=st, pdf_value=float(r["true"] / mult), pdf_raw=str(r["text"]), page=int(r["page"]),
                        ratio=1.0, note=nt)
    if small or npz.sig_digits(x) < 3 or per_inr:
        return res
    sigs = cells.df["raw"].map(npz.sig_digits).to_numpy()
    best, best_key = None, None
    for f in SCALE_FACTORS:
        for direction in (f, 1 / f):
            idx = _near(cells, x * direction)
            idx = idx[(np.abs(cells.true[idx]) > 0) & (sigs[idx] >= 4)]
            if len(idx):
                i, sc = _score(cells, idx, fw, period, cur, prev)
                key = (int(cells.scale[i] == f and direction > 1), sc[0], sc[1], int(sigs[i]))
                if best_key is None or key > best_key:
                    best, best_key, bf, bd = i, key, f, direction
    if best is not None:
        r = cells.df.loc[best]
        ctx = f"; table states {_unit_name(r['scale'])}" if r["scale"] != 1.0 else ""
        return dict(status="SCALE_ERROR", pdf_value=float(r["true"]), pdf_raw=str(r["text"]),
                    page=int(r["page"]), ratio=x / float(r["true"]),
                    note=f"xbrl = pdf {'x' if bd < 1 else '/'} {bf:g}{ctx}")
    return res


def _unit_name(s: float) -> str:
    return {1e7: "crore", 1e5: "lakh", 1e6: "million", 1e9: "billion", 1e3: "thousand"}.get(s, f"x{s:g}")


def verify_company(symbol: str, facts: pd.DataFrame, cells_df: pd.DataFrame | None, fy: str,
                   pdf_status: str = "ok") -> pd.DataFrame:
    rows = []
    cur, prev = year_regex(fy)
    cells = Cells(cells_df) if cells_df is not None and pdf_status == "ok" else None
    f = facts[facts["period"].isin(["CY", "PY"])]
    seen = set()
    for r in f.itertuples(index=False):
        x = is_numeric_fact(r.concept, r.value, r.unit)
        if x is None:
            continue
        key = (r.concept, r.dims, r.period)
        if key in seen:
            continue
        seen.add(key)
        base = dict(symbol=symbol, concept=r.concept, dims=r.dims, period=r.period, unit=r.unit or "",
                    xbrl_value=str(r.value), xbrl_num=x)
        if cells is None:
            res = dict(status="NO_PDF", pdf_value=np.nan, pdf_raw="", page=np.nan, ratio=np.nan, note=pdf_status)
        else:
            res = verify_fact(cells, x, r.concept, r.dims, r.period, r.unit or "", fact_words(r.concept, r.dims), cur, prev)
        rows.append({**base, **res})
    return pd.DataFrame(rows, columns=OUT_COLS)
