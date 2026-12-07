"""Employees & workers (Section A Q20) from the XBRL filings only (no PDF), with all checks of brsr/checks.py.

  python tools/xbrl_excel.py            -> results/BRSR_employees_workers_XBRL_only.xlsx

XBRL values come from results/values.csv.gz (xbrl_value); filings not in it (PDF missing on NSE) are fetched here.
"""
import gzip
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import pandas as pd  # noqa: E402

from brsr import engine, nse, xbrl  # noqa: E402
from brsr.checks import CNT, KIND, PRE, category, findings  # noqa: E402
from brsr.sections.workforce import SECTION  # noqa: E402

num = lambda x: float(x) if x not in (None, "") else None
vals, have = {}, set()
with gzip.open("results/values.csv.gz", "rt") as fh:
    for r in csv.DictReader(fh):
        if r["section"] == "workforce":
            vals[(r["fy"], r["symbol"], r["row"], r["col"])] = num(r["xbrl_value"])
            have.add((r["fy"], r["symbol"]))

# filings without a usable PDF: read their XBRL directly
listing = json.load(open("data/_listing.json"))
s = nse.session()
missing = []
for rec in listing:
    fy = f"{rec['fyFrom']}-{int(rec['fyFrom']) % 100 + 1:02d}"
    if fy in ("2024-25", "2025-26") and (fy, rec["symbol"]) not in have and rec.get("xbrlFile"):
        missing.append((fy, rec["symbol"], rec["xbrlFile"]))
for fy, sym, url in missing:
    p = os.path.join("data", sym, os.path.basename(url))
    try:
        if not os.path.exists(p):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(nse._get_archive(s, url))
        facts = xbrl.parse(p)
        idx, per = engine.index_facts(facts), engine.periods(facts)
        for row in SECTION.rows:
            for c in row.cells:
                vals[(fy, sym, row.key, c.col)] = engine.xbrl_value(idx, per, c)[0]
        have.add((fy, sym))
    except Exception as e:  # noqa: BLE001
        print("skip", fy, sym, e)
print(f"{len(have)} filings ({len(missing)} read from XBRL only)")

F = pd.DataFrame(findings(vals))
F["Category"] = F["row"].map(category)
rows_order = [f"{p}_{k}" for p in PRE for k in KIND]
writer = pd.ExcelWriter("results/BRSR_employees_workers_XBRL_only.xlsx", engine="openpyxl")
about = pd.DataFrame({"About": [
    "Employees & workers (BRSR Section A Q20) as filed in XBRL on NSE – NOT checked against the PDF.",
    "Counts are headcounts; percentages are 0–100 (XBRL stores fractions; multiplied by 100).",
    "Status: Error = at least one Error-level finding for the company/year; Review = only Review-level findings (may be genuine).",
    "Blank cell = not tagged in the XBRL.",
    f"Filings: {len(have)}. Findings: {len(F)} ({(F.level == 'Error').sum()} errors, {(F.level == 'Review').sum()} review).",
]})
about.to_excel(writer, sheet_name="About", index=False)
for fy in ("2024-25", "2025-26"):
    out = []
    for sym in sorted({k[1] for k in have if k[0] == fy}):
        f = F[(F.fy == fy) & (F.symbol == sym)]
        status = "Error" if (f.level == "Error").any() else "Review" if len(f) else "OK"
        types = "; ".join(dict.fromkeys(f.type))
        det = "\n".join(f"{c}: {t} – {d}" for c, t, d in zip(f.Category, f.type, f.details))
        for gname, col, pcol in (("Male", "Male/Number", "Male/Pct"), ("Female", "Female/Number", "Female/Pct"), ("Total", "Total", None)):
            rec = {"Symbol": sym, "Gender": gname, "Status": status, "Error types": types, "Error details": det}
            for r in rows_order:
                rec[f"{category(r)} (No.)"] = vals.get((fy, sym, r, col))
            for r in rows_order:
                rec[f"{category(r)} (%)"] = vals.get((fy, sym, r, pcol)) if pcol else None
            out.append(rec)
    pd.DataFrame(out).to_excel(writer, sheet_name=f"FY {fy}", index=False)
F.rename(columns={"symbol": "Symbol", "fy": "FY", "level": "Level", "type": "Type", "details": "Details"})[
    ["Symbol", "FY", "Category", "Level", "Type", "Details"]].sort_values(["Symbol", "FY", "Level"]).to_excel(writer, sheet_name="All findings", index=False)
F.groupby(["level", "type"]).agg(Findings=("type", "size"), Companies=("symbol", "nunique")).reset_index().rename(
    columns={"level": "Level", "type": "Type"}).to_excel(writer, sheet_name="Checks", index=False)
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
fills = {"Error": PatternFill("solid", fgColor="F8D7DA"), "Review": PatternFill("solid", fgColor="FFF3CD")}
for ws in writer.book.worksheets:
    ws.freeze_panes = "C2" if ws.title.startswith("FY") else "A2"
    for c in ws[1]:
        c.font = Font(bold=True)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    for col in ws.columns:
        h = str(col[0].value or "")
        ws.column_dimensions[col[0].column_letter].width = (70 if h in ("Error details", "Details", "About") else
                                                            32 if h in ("Error types", "Type", "Category") else
                                                            14 if ws.title.startswith("FY") else 22)
    if ws.title.startswith("FY") or ws.title == "All findings":
        stcol = [c.value for c in ws[1]].index("Status" if ws.title.startswith("FY") else "Level")
        for row in ws.iter_rows(min_row=2):
            f = fills.get(row[stcol].value)
            if f:
                row[stcol].fill = f
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
writer.close()
print(F.groupby(["level", "type"]).size().to_string())
