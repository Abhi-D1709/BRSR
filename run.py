#!/usr/bin/env python3
"""Extract BRSR sections from XBRL, verify against the PDF (source of truth), write CSVs.

Examples:
  python run.py --symbol INFY TCS                        # download latest NSE filings, all sections
  python run.py --symbol INFY --fy 2025-26 --section energy
  python run.py --xbrl x.xml --pdf x.pdf --name ACME     # local files
  python run.py --xbrl x.xml --dump Scope                # list XBRL facts matching a keyword
"""
import argparse
import csv
import json
import os

from brsr import engine, xbrl
from brsr.sections import SECTIONS

OK = ("MATCH", "NOT_REPORTED", "BASIS_DIFF")
FIELDS = ["symbol", "section", "row", "col", "status", "confidence", "xbrl_raw", "xbrl_unit", "xbrl_value", "pdf_value", "final_value",
          "pdf_raw", "pdf_page", "concept", "xbrl_context", "note", "check"]


def load_overrides(path="config/overrides.json"):
    return json.load(open(path)) if os.path.exists(path) else {}


def process(name, xbrl_path, pdf_path, sections, overrides, outdir):
    facts = xbrl.parse(xbrl_path)
    rows = []
    for sname in sections:
        sec = SECTIONS[sname]
        ov = overrides.get(name, {}).get(sname)
        if ov:
            sec = sec.with_overrides(ov)
        for r in engine.run_section(sec, facts, pdf_path):
            r["symbol"] = name
            rows.append(r)
    with open(os.path.join(outdir, f"{name}.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"{name}:")
    for sname in sections:
        rs = [r for r in rows if r["section"] == sname]
        ok = sum(r["status"] in OK for r in rs)
        print(f"  {sname:<13} {ok}/{len(rs)} ok")
        for r in rs:
            if r["status"] not in OK:
                print(f"    {r['status']:<13} {r['row']}/{r['col']}: xbrl={r['xbrl_value']} pdf={r['pdf_raw']}"
                      f" (p{r['pdf_page']}, {r['confidence']}) {r['note']}")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol", nargs="*", default=[])
    ap.add_argument("--fy", help="e.g. 2025-26 (default: latest)")
    ap.add_argument("--xbrl")
    ap.add_argument("--pdf")
    ap.add_argument("--name", help="label for local files")
    ap.add_argument("--section", nargs="*", default=list(SECTIONS), choices=list(SECTIONS))
    ap.add_argument("--dump", metavar="KEYWORD")
    ap.add_argument("--out", default="output")
    ap.add_argument("--listing", help="bulk NSE listing JSON (tools/listing.py) to avoid per-symbol lookups")
    ap.add_argument("--skip-done", action="store_true", help="reuse <out>/<SYMBOL>.csv if present (resume a run)")
    a = ap.parse_args()

    if a.dump:
        for f in xbrl.parse(a.xbrl):
            if a.dump.lower() in f.signature:
                print(f.period_end, f.concept, f.dims, f.unit, f.decimals, f.value, sep=" | ")
        return

    os.makedirs(a.out, exist_ok=True)
    overrides = load_overrides()
    review, summary = [], []

    def handle(name, x, pdf, rows=None):
        rows = rows if rows is not None else process(name, x, pdf, a.section, overrides, a.out)
        review.extend(r for r in rows if r["status"] not in OK or r["confidence"] != "high"
                      or (r["note"] or "").startswith("[override]"))
        rec = {"symbol": name, "result": "ok", "values": len(rows)}
        for st in ("MATCH", "NOT_REPORTED", "BASIS_DIFF", "MISMATCH", "MISTAGGED", "SCALE_ERROR", "UNIT_MISMATCH", "PDF_NOT_FOUND", "PDF_UNCONFIRMED", "XBRL_INCONSISTENT", "XBRL_MISSING"):
            rec[st] = sum(r["status"] == st for r in rows)
        summary.append(rec)

    if a.xbrl and a.pdf:
        handle(a.name or os.path.splitext(os.path.basename(a.xbrl))[0], a.xbrl, a.pdf)
    if a.symbol:
        from brsr import nse
        s = nse.session()
        if a.listing:
            nse.use_listing(json.load(open(a.listing)))
        for sym in a.symbol:
            sym = sym.upper()
            done = os.path.join(a.out, f"{sym}.csv")
            if a.skip_done and os.path.exists(done):
                handle(sym, None, None, list(csv.DictReader(open(done))))
                continue
            try:
                pdf, x, _ = nse.download(sym, a.fy, os.path.join("data", sym), s)
            except Exception as e:  # keep going on other companies
                print(f"{sym}: SKIPPED - {e}")
                summary.append({"symbol": sym, "result": f"skipped: {e}"})
                continue
            try:
                handle(sym, x, pdf)
            except Exception as e:
                print(f"{sym}: ERROR - {e!r}")
                summary.append({"symbol": sym, "result": f"error: {e!r}"})
    if not summary:
        ap.error("need --symbol or --xbrl/--pdf")

    with open(os.path.join(a.out, "review.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(review)
    keys = ["symbol", "result", "values", "MATCH", "NOT_REPORTED", "BASIS_DIFF", "MISMATCH", "MISTAGGED", "SCALE_ERROR", "UNIT_MISMATCH",
            "PDF_NOT_FOUND", "PDF_UNCONFIRMED", "XBRL_INCONSISTENT", "XBRL_MISSING"]
    with open(os.path.join(a.out, "summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(summary)
    print(f"\n{len(review)} rows need review -> {os.path.join(a.out, 'review.csv')}; summary -> summary.csv")


if __name__ == "__main__":
    main()
