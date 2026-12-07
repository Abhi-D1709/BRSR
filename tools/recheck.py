"""Re-apply the workforce arithmetic post-pass (brsr/sections/workforce.check_arithmetic) to existing run outputs,
in place, without re-reading PDFs. Use after changing those rules.

  python tools/recheck.py output/v4_fy2025-26 output/v4shards/*
"""
import csv
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run  # noqa: E402
from brsr.sections.workforce import check_arithmetic  # noqa: E402

n = 0
for d in sys.argv[1:]:
    for p in glob.glob(os.path.join(d, "*.csv")):
        if os.path.basename(p) in ("summary.csv", "review.csv"):
            continue
        rows = list(csv.DictReader(open(p)))
        wf = [r for r in rows if r["section"] == "workforce"]
        if wf:
            check_arithmetic(wf)
            for r in rows:
                r.setdefault("check", "")
            with open(p, "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=run.FIELDS, extrasaction="ignore")
                w.writeheader()
                w.writerows(rows)
            n += 1
print(f"rechecked {n} files")
