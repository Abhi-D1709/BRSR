"""Verify XBRL facts against extracted PDF cells.

python tools/verify.py --fy 2025-26 [--symbols A,B] [--cells-dir data/pdfcells/2025-26]
Reads data/facts_fy{fy}.parquet + <cells-dir>/{SYMBOL}.parquet (+ _log*.csv) -> data/verified_fy{fy}.parquet
"""
from __future__ import annotations

import argparse
import csv
import glob
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from brsr import verify  # noqa: E402

# Same fixed schema as tools/extract.py LOG_COLS. Positional, so old 10-column headers still map correctly.
LOG_COLS = ["symbol", "status", "pages_total", "page_start", "page_end", "pages_docling", "n_tables", "seconds", "mode",
            "error", "parquet_kb", "source", "pdf_url_used"]


def read_logs(cdir):
    """Return {symbol: status} from every _log*.csv: one row per symbol, preferring 'ok', else the last row seen."""
    chosen = {}
    for p in sorted(glob.glob(os.path.join(cdir, "_log*.csv"))):
        with open(p, newline="") as fh:
            for row in csv.DictReader(fh, fieldnames=LOG_COLS):  # extra fields -> None key, short rows -> None values
                sym = row.get("symbol")
                if not sym or sym == "symbol":  # skip any header line
                    continue
                st = row.get("status") or ""
                if chosen.get(sym) == "ok" and st != "ok":
                    continue
                chosen[sym] = st
    return chosen


def read_log_urls(cdir):
    """{symbol: pdf_url_used} from logs (rows that have it; later rows win). Old rows lack the field."""
    urls = {}
    for p in sorted(glob.glob(os.path.join(cdir, "_log*.csv"))):
        with open(p, newline="") as fh:
            for row in csv.DictReader(fh, fieldnames=LOG_COLS):
                if row.get("symbol") and row.get("status") == "ok" and row.get("pdf_url_used"):
                    urls[row["symbol"]] = row["pdf_url_used"]
    return urls


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fy", default="2025-26")
    ap.add_argument("--symbols", default="")
    ap.add_argument("--cells-dir", default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    cdir = a.cells_dir or f"data/pdfcells/{a.fy}"
    facts_path = f"data/facts_fy{a.fy}.parquet"
    status = read_logs(cdir)
    used = read_log_urls(cdir)
    have = {os.path.basename(p)[:-8] for p in glob.glob(os.path.join(cdir, "*.parquet"))}
    syms = [s for s in a.symbols.split(",") if s] or sorted(have | set(status))
    t0 = time.time()
    out = []
    for s in syms:
        facts = pd.read_parquet(facts_path, filters=[("symbol", "==", s)])
        if facts.empty:
            continue
        cells = pd.read_parquet(os.path.join(cdir, f"{s}.parquet")) if s in have else None
        st = status.get(s, "ok" if s in have else "no_pdf")
        out.append(verify.verify_company(s, facts, cells, a.fy, st))
    res = pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=verify.OUT_COLS)
    res["pdf_url"] = res["symbol"].map(used).fillna("")
    path = a.out or f"data/verified_fy{a.fy}.parquet"
    res.to_parquet(path, index=False)
    print(res.groupby(["symbol", "status"]).size().unstack(fill_value=0).to_string())
    print(f"{len(res)} rows -> {path} in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
