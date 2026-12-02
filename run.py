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

OK = ("MATCH", "NOT_REPORTED")
FIELDS = ["symbol", "section", "row", "col", "status", "confidence", "xbrl_raw", "xbrl_unit", "xbrl_value", "pdf_value", "final_value",
          "pdf_raw", "pdf_page", "concept", "xbrl_context", "note"]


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
    a = ap.parse_args()

    if a.dump:
        for f in xbrl.parse(a.xbrl):
            if a.dump.lower() in f.signature:
                print(f.period_end, f.concept, f.dims, f.unit, f.decimals, f.value, sep=" | ")
        return

    jobs = []
    if a.xbrl and a.pdf:
        jobs.append((a.name or os.path.splitext(os.path.basename(a.xbrl))[0], a.xbrl, a.pdf))
    if a.symbol:
        from brsr import nse
        for s in a.symbol:
            try:
                pdf, x, _ = nse.download(s, a.fy, os.path.join("data", s.upper()))
                jobs.append((s.upper(), x, pdf))
            except Exception as e:  # keep going on other companies
                print(f"{s}: DOWNLOAD FAILED - {e}")
    if not jobs:
        ap.error("need --symbol or --xbrl/--pdf")

    os.makedirs(a.out, exist_ok=True)
    overrides = load_overrides()
    review = []
    for name, x, pdf in jobs:
        rows = process(name, x, pdf, a.section, overrides, a.out)
        review += [r for r in rows if r["status"] not in OK or r["confidence"] != "high"
                   or (r["note"] or "").startswith("[override]")]
    with open(os.path.join(a.out, "review.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(review)
    print(f"\n{len(review)} rows need review -> {os.path.join(a.out, 'review.csv')}")


if __name__ == "__main__":
    main()
