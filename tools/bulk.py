"""Bulk verification: pipelined downloads (threads, network-bound) + parsing (processes, CPU-bound).

  python tools/bulk.py config/symbols_all_fy2025-26.txt --out output/full [--workers N] [--downloads M]

- One NSE bulk listing request instead of one lookup per company.
- Downloads run in a thread pool; each company is parsed in a process pool as soon as its files arrive.
- Resumable: companies with an existing <out>/<SYMBOL>.csv are skipped.
- Writes <out>/summary.csv, <out>/review.csv, then publishes results/ for the dashboard.
"""
import argparse
import concurrent.futures as cf
import csv
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

STATUSES = ("MATCH", "NOT_REPORTED", "BASIS_DIFF", "MISMATCH", "MISTAGGED", "SCALE_ERROR", "UNIT_MISMATCH",
            "PDF_NOT_FOUND", "PDF_UNCONFIRMED", "XBRL_INCONSISTENT", "XBRL_MISSING")


def _work(sym: str, xml: str, pdf: str, out: str, sections: list[str] | None = None) -> tuple[str, list[dict] | None, str]:
    """Runs in a worker process: parse + verify one company, write <out>/<sym>.csv."""
    import contextlib
    import io
    import run
    from brsr.sections import SECTIONS
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            rows = run.process(sym, xml, pdf, sections or list(SECTIONS), run.load_overrides(), out)
        return sym, rows, "ok"
    except Exception as e:  # noqa: BLE001
        return sym, None, f"error: {e!r}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("symbols")
    ap.add_argument("--out", default="output/full")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--downloads", type=int, default=6, help="parallel downloads (be polite to NSE)")
    ap.add_argument("--fy", default=None, help="e.g. 2024-25 (default: latest filing)")
    ap.add_argument("--section", nargs="*", default=None, help="only these sections (default: all)")
    ap.add_argument("--no-publish", action="store_true", help="don't refresh results/")
    a = ap.parse_args()

    from brsr import nse
    import run

    syms = [t for line in open(a.symbols) if not line.lstrip().startswith("#") for t in line.split()]
    os.makedirs(a.out, exist_ok=True)
    s = nse.session()
    listing = "data/_listing.json"
    nse.use_listing(json.load(open(listing)) if os.path.exists(listing) else nse.list_all(s))

    summary: dict[str, dict] = {}
    todo = []
    for sym in syms:
        p = os.path.join(a.out, f"{sym.upper()}.csv")
        if os.path.exists(p):
            summary[sym.upper()] = {"symbol": sym.upper(), "rows": list(csv.DictReader(open(p)))}
        else:
            todo.append(sym.upper())
    print(f"{len(syms)} symbols, {len(summary)} already done, {len(todo)} to do "
          f"({a.downloads} download threads, {a.workers} parse processes)", flush=True)

    t0, done = time.time(), 0
    src: dict[str, str] = {}

    def fetch(sym):
        return sym, nse.download(sym, a.fy, os.path.join("data", sym), nse.session())

    with cf.ThreadPoolExecutor(a.downloads) as dl, cf.ProcessPoolExecutor(a.workers) as pp:
        dfuts = {dl.submit(fetch, sym): sym for sym in todo}
        pfuts = {}
        for f in cf.as_completed(dfuts):
            sym = dfuts[f]
            try:
                _, (pdf, xml, rec) = f.result()
                src[sym] = rec.get("pdf_source", "BRSR")
            except Exception as e:  # noqa: BLE001
                summary[sym] = {"symbol": sym, "result": f"skipped: {e}"}
                done += 1
                continue
            pfuts[pp.submit(_work, sym, xml, pdf, a.out, a.section)] = sym
        for f in cf.as_completed(pfuts):
            sym, rows, res = f.result()
            summary[sym] = {"symbol": sym, "rows": rows} if rows is not None else {"symbol": sym, "result": res}
            done += 1
            if done % 25 == 0:
                rate = done / (time.time() - t0)
                print(f"  {done}/{len(todo)} done, {rate * 60:.1f}/min, ~{(len(todo) - done) / rate / 60:.0f} min left",
                      flush=True)

    # summary.csv / review.csv
    srows, review = [], []
    for sym in syms:
        r = summary.get(sym.upper())
        if r is None:
            continue
        if "rows" in r:
            rows = r["rows"]
            rec = {"symbol": sym.upper(), "result": "ok", "values": len(rows), "pdf_source": src.get(sym.upper(), "")}
            rec.update({st: sum(x["status"] == st for x in rows) for st in STATUSES})
            review += [x for x in rows if x["status"] not in run.OK or x["confidence"] != "high"
                       or (x.get("note") or "").startswith("[override]")]
        else:
            rec = {"symbol": sym.upper(), "result": r["result"]}
        srows.append(rec)
    with open(os.path.join(a.out, "summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["symbol", "result", "values", "pdf_source", *STATUSES])
        w.writeheader()
        w.writerows(srows)
    with open(os.path.join(a.out, "review.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=run.FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(review)
    ok = sum(r["result"] == "ok" for r in srows)
    print(f"finished: {ok} verified, {len(srows) - ok} skipped/errors, {(time.time() - t0) / 60:.0f} min", flush=True)
    if not a.no_publish:
        os.system(f"{sys.executable} tools/publish.py {a.out}")   # for several FYs: publish.py dir1 dir2


if __name__ == "__main__":
    main()
