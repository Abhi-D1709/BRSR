"""Collect run outputs into results/ (the dashboard's data).

  python tools/publish.py output/fy2025-26 output/fy2024-25      # FY taken from 'fyYYYY-YY' in the dir name

Writes results/values.csv.gz (every value, all companies, all FYs) and results/summary.csv.
Within one FY the newest file per symbol wins.
Manually verified values in config/manual_values.csv (fy,symbol,section,row,col,value,note) override the
pipeline's final_value with status MANUAL.
"""
import csv
import glob
import gzip
import os
import re
import sys

OUT = "results"


def fy_of(d: str) -> str:
    m = re.search(r"fy(\d{4}-\d{2})", d)
    return m.group(1) if m else ""


def main(dirs: list[str]) -> None:
    os.makedirs(OUT, exist_ok=True)
    per_symbol: dict[tuple, str] = {}
    summary: dict[tuple, dict] = {}
    for d in dirs:
        fy = fy_of(d)
        for p in glob.glob(os.path.join(d, "*.csv")):
            name = os.path.basename(p)[:-4]
            if name in ("summary", "review"):
                continue
            k = (fy, name)
            if k not in per_symbol or os.path.getmtime(p) > os.path.getmtime(per_symbol[k]):
                per_symbol[k] = p
        sp = os.path.join(d, "summary.csv")
        if os.path.exists(sp):
            for r in csv.DictReader(open(sp)):
                k = (fy, r["symbol"])
                old = summary.get(k)
                if old is None or old["result"] != "ok":      # an "ok" result beats a skip
                    summary[k] = {"fy": fy, **r}

    rows, fields = [], None
    for k in sorted(per_symbol, key=lambda k: (k[1], k[0])):
        with open(per_symbol[k]) as fh:
            rd = csv.DictReader(fh)
            fields = fields or ["fy", *rd.fieldnames]
            rows += [{"fy": k[0], **r} for r in rd]
    manual = {}
    if os.path.exists("config/manual_values.csv"):
        for r in csv.DictReader(open("config/manual_values.csv")):
            manual[(r["fy"], r["symbol"], r["section"], r["row"], r["col"])] = r
    n_manual = 0
    for r in rows:
        m = manual.get((r["fy"], r["symbol"], r["section"], r["row"], r["col"]))
        if m:
            r["status"], r["final_value"], r["confidence"] = "MANUAL", m["value"], "high"
            r["note"] = (r["note"] + "; " if r["note"] else "") + "manually verified: " + m["note"]
            n_manual += 1
    with gzip.open(os.path.join(OUT, "values.csv.gz"), "wt", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    if os.path.exists(os.path.join(OUT, "values.csv")):
        os.remove(os.path.join(OUT, "values.csv"))
    # wide employees & workers table (Section A Q20), final values
    cols = ["Total", "Male/Number", "Male/Pct", "Female/Number", "Female/Pct"]
    wide: dict = {}
    for r in rows:
        if r["section"] == "workforce":
            w = wide.setdefault((r["symbol"], r["fy"], r["row"]), {"symbol": r["symbol"], "fy": r["fy"], "row": r["row"], "flags": set()})
            w[r["col"]] = r["final_value"]
            if r["status"] not in ("MATCH", "NOT_REPORTED", "MANUAL"):
                w["flags"].add(r["status"])
    with open(os.path.join(OUT, "employees_workers.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["symbol", "fy", "row", *cols, "flags"])
        w.writeheader()
        for k in sorted(wide):
            x = wide[k]
            x["flags"] = ",".join(sorted(x["flags"])) or "OK"
            w.writerow(x)
    srows = sorted(summary.values(), key=lambda r: (r["symbol"], r["fy"]))
    sfields = list(dict.fromkeys(k for r in srows for k in r))
    with open(os.path.join(OUT, "summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=sfields)
        w.writeheader()
        w.writerows(srows)
    print(f"{len(per_symbol)} company-years, {len(rows)} values ({n_manual} manual) -> {OUT}/")


if __name__ == "__main__":
    main(sys.argv[1:] or ["output"])
