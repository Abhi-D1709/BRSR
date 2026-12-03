"""Collect run outputs into results/ (the dashboard's data).

  python tools/publish.py output/alla output/allb ...      # newest file per symbol wins

Writes results/values.csv (every value, all companies) and results/summary.csv.
"""
import csv
import glob
import os
import sys

OUT = "results"


def main(dirs: list[str]) -> None:
    os.makedirs(OUT, exist_ok=True)
    per_symbol: dict[str, str] = {}
    summary: dict[str, dict] = {}
    for d in dirs:
        for p in glob.glob(os.path.join(d, "*.csv")):
            name = os.path.basename(p)[:-4]
            if name in ("summary", "review"):
                continue
            if name not in per_symbol or os.path.getmtime(p) > os.path.getmtime(per_symbol[name]):
                per_symbol[name] = p
        sp = os.path.join(d, "summary.csv")
        if os.path.exists(sp):
            for r in csv.DictReader(open(sp)):
                old = summary.get(r["symbol"])
                if old is None or old["result"] != "ok":      # an "ok" result beats a skip
                    summary[r["symbol"]] = r

    rows, fields = [], None
    for sym in sorted(per_symbol):
        with open(per_symbol[sym]) as fh:
            rd = csv.DictReader(fh)
            fields = fields or rd.fieldnames
            rows += list(rd)
    with open(os.path.join(OUT, "values.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    srows = list(summary.values())
    sfields = list(dict.fromkeys(k for r in srows for k in r))
    with open(os.path.join(OUT, "summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=sfields)
        w.writeheader()
        w.writerows(srows)
    print(f"{len(per_symbol)} companies, {len(rows)} values -> {OUT}/")


if __name__ == "__main__":
    main(sys.argv[1:] or ["output"])
