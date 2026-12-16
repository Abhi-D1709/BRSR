"""Low-memory exports: read the facts parquet in batches, label each batch, write straight into a zip.

A full FY is ~1.75M values; building it as one labelled DataFrame + CSV needs >3 GB and kills the dashboard.
Here peak memory is one batch plus the compressed output.
"""
from __future__ import annotations

import io
import json
import os
import re
import zipfile
from functools import lru_cache

import pandas as pd
import pyarrow.parquet as pq

from . import view
from .taxonomy import GROUP_TITLES, label, layout

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
BATCH = 100_000
EXCEL_MAX_ROWS = 200_000      # long format; bigger -> zipped CSV
EXCEL_MAX_COLS = 16_000       # Excel's hard limit is 16,384


def path(fy: str) -> str:
    return os.path.join(DATA, f"facts_fy{fy}.parquet")


@lru_cache
def groups() -> dict:
    return view.concept_groups()


@lru_cache(maxsize=None)
def concept_label(c: str) -> str:
    return view.clean(label(c))


@lru_cache(maxsize=None)
def dims_label(d: str) -> str:
    if not d:
        return ""
    out = []
    for ax, m in json.loads(d).items():
        if m in layout()["labels"]:
            m = view.clean(label(m))
        else:
            t = re.search(r"(\d+)$", m)
            m = f"#{t.group(1)}" if t else m
        out.append(f"{view.clean(label(ax))}: {m}")
    return "; ".join(out)


@lru_cache
def meta(fy: str) -> pd.DataFrame:
    return pd.read_csv(os.path.join(DATA, f"filings_fy{fy}.csv")).set_index("symbol")[["rank", "company"]]


def batches(fy: str, symbols=None, sections=None, columns=None):
    """Raw facts of one FY in batches, filtered by company and section (A, B, P1..P9, Other)."""
    g = groups()
    for b in pq.ParquetFile(path(fy)).iter_batches(batch_size=BATCH, columns=columns):
        df = b.to_pandas()
        if symbols is not None:
            df = df[df["symbol"].isin(symbols)]
        sec = df["concept"].map(lambda c: g.get(c, "Other"))
        if sections is not None:
            keep = sec.isin(sections)
            df, sec = df[keep], sec[keep]
        if len(df):
            yield df.assign(section=sec)


def count(fys, symbols=None, sections=None) -> int:
    return sum(len(df) for fy in fys for df in batches(fy, symbols, sections, columns=["symbol", "concept"]))


def label_batch(fy: str, df: pd.DataFrame) -> pd.DataFrame:
    m = meta(fy).reindex(df["symbol"])
    return pd.DataFrame({
        "fy": fy, "rank": m["rank"].to_numpy(), "symbol": df["symbol"].to_numpy(), "company": m["company"].to_numpy(),
        "section": df["section"].to_numpy(), "disclosure": df["concept"].map(concept_label).to_numpy(),
        "breakdown": df["dims"].map(dims_label).to_numpy(),
        "period": df["period"].map(lambda p: view.fy_label(fy, p)).to_numpy(),
        "value": df["value"].to_numpy(), "unit": df["unit"].to_numpy(),
        "xbrl_element": df["concept"].to_numpy(), "xbrl_dimensions": df["dims"].to_numpy(),
    })


def long_frame(fy: str, symbols=None, sections=None) -> pd.DataFrame:
    """Labelled long table; only for small selections (one company, Excel)."""
    parts = [label_batch(fy, df) for df in batches(fy, symbols, sections)]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def wide_frame(fy: str, symbols=None, section: str | None = None) -> pd.DataFrame:
    """One row per company, one column per disclosure x breakdown x year, for one section."""
    cells: dict = {}
    cols: dict = {}
    for df in batches(fy, symbols, [section] if section else None):
        for s, c, d, p, v in zip(df["symbol"], df["concept"], df["dims"], df["period"], df["value"]):
            name = concept_label(c) + (f" | {dims_label(d)}" if d else "") + f" | {view.fy_label(fy, p)}"
            cols.setdefault(name, len(cols))
            cells.setdefault(s, {}).setdefault(name, v)
    if not cells:
        return pd.DataFrame()
    out = pd.DataFrame.from_dict(cells, orient="index")
    out = out[sorted(out.columns, key=cols.get)]
    m = meta(fy).reindex(out.index)
    out.insert(0, "company", m["company"])
    out.insert(0, "rank", m["rank"])
    out.insert(0, "fy", fy)
    return out.rename_axis("symbol").reset_index().sort_values("rank")


def long_zip(fys, symbols=None, sections=None) -> bytes:
    """One CSV per FY, written batch by batch into a zip."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for fy in fys:
            with z.open(f"BRSR_FY{fy}_long.csv", "w", force_zip64=True) as raw, \
                    io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as fh:
                first = True
                for df in batches(fy, symbols, sections):
                    label_batch(fy, df).to_csv(fh, index=False, header=first)
                    first = False
    return buf.getvalue()


def wide_zip(fys, symbols=None, sections=None) -> bytes:
    """One CSV per FY and section (a single all-sections table would have ~10,000 columns)."""
    secs = sections or list(GROUP_TITLES)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for fy in fys:
            for s in secs:
                df = wide_frame(fy, symbols, s)
                if len(df):
                    with z.open(f"BRSR_FY{fy}_{s}_wide.csv", "w", force_zip64=True) as raw, \
                            io.TextIOWrapper(raw, encoding="utf-8-sig", newline="") as fh:
                        df.to_csv(fh, index=False)
                del df
    return buf.getvalue()


def excel(fys, symbols=None, sections=None, wide=False) -> bytes:
    """Small selections only (caller checks count() first). Wide: one sheet per FY x section."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as xw:
        for fy in fys:
            if wide:
                for s in sections:
                    df = wide_frame(fy, symbols, s)
                    if len(df):
                        df.iloc[:, :EXCEL_MAX_COLS].to_excel(xw, sheet_name=f"{fy} {s}"[:31], index=False)
            else:
                long_frame(fy, symbols, sections).to_excel(xw, sheet_name=f"FY{fy}", index=False)
    return buf.getvalue()
