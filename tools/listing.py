"""Fetch NSE's BRSR listing (all FYs filed since FROM) -> data/_listing.json and config/symbols_all_fy<..>.txt.

  python tools/listing.py 2025 2024      # FY 2025-26 and FY 2024-25 symbol lists
"""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from brsr import nse  # noqa: E402

fys = [int(a) for a in sys.argv[1:]] or [2025]
recs = nse.list_all(from_date=f"01-04-{min(fys)}", to_date=datetime.date.today().strftime("%d-%m-%Y"))
os.makedirs("data", exist_ok=True)
json.dump(recs, open("data/_listing.json", "w"))
for fy_from in fys:
    syms = sorted({r["symbol"] for r in recs if int(r.get("fyFrom") or 0) == fy_from})
    path = f"config/symbols_all_fy{fy_from}-{(fy_from + 1) % 100:02d}.txt"
    with open(path, "w") as fh:
        fh.write(f"# All NSE symbols with an FY {fy_from}-{(fy_from + 1) % 100:02d} BRSR filing (NSE listing)\n")
        fh.write("\n".join(syms) + "\n")
    print(f"FY{fy_from}: {len(syms)} symbols -> {path}")
print(f"{len(recs)} filings")
