#!/usr/bin/env python3
"""Extract a BRSR section from XBRL, verify it against the PDF, write CSV.

Examples:
  python run.py --symbol INFY --fy 2024-25              # download from NSE, then reconcile
  python run.py --xbrl data/x.xml --pdf data/x.pdf      # local files
  python run.py --xbrl data/x.xml --dump remuneration   # list XBRL facts matching a keyword
"""
import argparse
import csv
import os
import sys

from brsr import pdf as pdfx, xbrl
from brsr.compare import reconcile
from brsr.sections import remuneration

SECTIONS = {remuneration.NAME: remuneration}


def keys_for(sec):
    ks = [(r, g, m) for r in sec.ROWS for g in sec.GENDERS for m in sec.MEASURES]
    return ks + [sec.FEMALE_WAGES_KEY]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbol")
    ap.add_argument("--fy", help="e.g. 2024-25")
    ap.add_argument("--xbrl")
    ap.add_argument("--pdf")
    ap.add_argument("--section", default="remuneration", choices=SECTIONS)
    ap.add_argument("--dump", metavar="KEYWORD", help="print XBRL facts whose concept/dims contain KEYWORD")
    ap.add_argument("--out", default="output")
    a = ap.parse_args()

    if a.symbol:
        a.pdf, a.xbrl, _ = __import__("brsr.nse", fromlist=["x"]).download(
            a.symbol, a.fy, os.path.join("data", a.symbol.upper()))
    if not a.xbrl:
        ap.error("need --symbol or --xbrl")

    facts = xbrl.parse(a.xbrl)
    if a.dump:
        for f in facts:
            if a.dump.lower() in f.signature:
                print(f.period_end, f.concept, f.dims, f.unit, f.decimals, f.value, sep=" | ")
        return
    if not a.pdf:
        ap.error("need --pdf")

    sec = SECTIONS[a.section]
    rows = reconcile(sec.extract_xbrl(facts), pdfx.extract_rows(a.pdf, sec), keys_for(sec))

    os.makedirs(a.out, exist_ok=True)
    name = (a.symbol or os.path.splitext(os.path.basename(a.xbrl))[0]) + f"_{sec.NAME}.csv"
    path = os.path.join(a.out, name)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    bad = [r for r in rows if r["status"] not in ("MATCH", "NOT_REPORTED")]
    print(f"{sec.TITLE}: {len(rows) - len(bad)}/{len(rows)} match -> {path}")
    for r in bad:
        print(f"  {r['status']:<14} {r['row']}/{r['gender']}/{r['measure']}: "
              f"xbrl={r['xbrl_value']} pdf={r['pdf_raw']} (p{r['pdf_page']}) {r['note']}")
    sys.exit(1 if any(r["status"] in ("MISMATCH", "SCALE_ERROR") for r in bad) else 0)


if __name__ == "__main__":
    main()
