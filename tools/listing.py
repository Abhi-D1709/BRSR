"""Fetch NSE's bulk BRSR listing -> data/_listing.json and config/symbols_all_<fy>.txt.

  python tools/listing.py 2025        # FY 2025-26 (fyFrom = 2025)
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from brsr import nse  # noqa: E402

fy_from = int(sys.argv[1]) if len(sys.argv) > 1 else 2025
recs = nse.list_all()
os.makedirs("data", exist_ok=True)
json.dump(recs, open("data/_listing.json", "w"))
syms = sorted({r["symbol"] for r in recs if int(r.get("fyFrom") or 0) == fy_from})
path = f"config/symbols_all_fy{fy_from}-{(fy_from + 1) % 100:02d}.txt"
with open(path, "w") as fh:
    fh.write(f"# All NSE symbols with an FY {fy_from}-{(fy_from + 1) % 100:02d} BRSR filing (NSE bulk listing)\n")
    fh.write("\n".join(syms) + "\n")
print(f"{len(recs)} filings; {len(syms)} symbols for FY{fy_from} -> {path}")
