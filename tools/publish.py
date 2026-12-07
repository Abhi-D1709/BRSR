"""Collect run outputs into results/ (the dashboard's data).

  python tools/publish.py output/fy2025-26 output/fy2024-25      # FY taken from 'fyYYYY-YY' in the dir name

Writes results/values.csv.gz (every value, all companies, all FYs) and results/summary.csv.
Within one FY the newest file per symbol wins.
"""
import csv
import glob
import gzip
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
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
    # employees & workers: arithmetic / plausibility checks on the final values (all FYs together)
    from brsr.checks import findings
    wf = [r for r in rows if r["section"] == "workforce"]
    num = lambda x: float(x) if x not in (None, "") else None
    found = findings({(r["fy"], r["symbol"], r["row"], r["col"]): num(r["final_value"]) for r in wf})
    errs, revs = {}, {}
    for f in found:
        (errs if f["level"] == "Error" else revs).setdefault((f["fy"], f["symbol"], f["row"]), []).append(f"{f['type']}: {f['details']}")
    for r in rows:
        k = (r["fy"], r["symbol"], r["row"])
        r["check"] = "; ".join(errs.get(k, [])) if r["section"] == "workforce" else ""
        r["review"] = "; ".join(revs.get(k, [])) if r["section"] == "workforce" else ""
    fields = list(dict.fromkeys([*fields, "check", "review"]))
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
            w = wide.setdefault((r["symbol"], r["fy"], r["row"]), {"symbol": r["symbol"], "fy": r["fy"], "row": r["row"], "flags": set(), "checks": set(), "review": set()})
            w[r["col"]] = r["final_value"]
            if r["status"] not in ("MATCH", "NOT_REPORTED"):
                w["flags"].add(r["status"])
            for c in filter(None, (r.get("check") or "").split("; ")):
                w["checks"].add(c)
            for c in filter(None, (r.get("review") or "").split("; ")):
                w["review"].add(c)
    with open(os.path.join(OUT, "employees_workers.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["symbol", "fy", "row", *cols, "flags", "checks", "review"])
        w.writeheader()
        for k in sorted(wide):
            x = wide[k]
            x["flags"] = ",".join(sorted(x["flags"])) or "OK"
            x["checks"] = "; ".join(sorted(x["checks"]))
            x["review"] = "; ".join(sorted(x["review"]))
            w.writerow(x)
    srows = sorted(summary.values(), key=lambda r: (r["symbol"], r["fy"]))
    sfields = list(dict.fromkeys(k for r in srows for k in r))
    with open(os.path.join(OUT, "summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=sfields)
        w.writeheader()
        w.writerows(srows)
    print(f"{len(per_symbol)} company-years, {len(rows)} values -> {OUT}/")


if __name__ == "__main__":
    main(sys.argv[1:] or ["output"])
