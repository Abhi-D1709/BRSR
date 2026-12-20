"""Stage 2 step 1: extract BRSR PDF cells -> data/pdfcells/{fy}/{SYMBOL}.parquet (resumable, shardable).

python tools/extract.py --fy 2025-26 [--limit N] [--symbols A,B] [--shard i/n] [--mode fast|accurate] [--workers 2]
Text-first: PyMuPDF tables/lines, Docling only on pages where XBRL facts remain unexplained (see brsr/pdf.py).
"""
import argparse
import multiprocessing as mp
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Fixed log schema: every _log_*.csv row is written with exactly these columns, so the header never depends on which row came first.
LOG_COLS = ["symbol", "status", "pages_total", "page_start", "page_end", "pages_docling", "n_tables", "seconds", "mode",
            "error", "parquet_kb", "source", "pdf_url_used"]


def work(jobs, a, logf):
    from brsr import pdf
    facts_all = ROOT / f"data/facts_fy{a.fy}.parquet"
    threads = max(1, 4 // a.workers)
    for sym, url in jobs:
        dest = ROOT / f"data/pdfcells/{a.fy}/{sym}.parquet"
        log = dict(symbol=sym, status="ok", pages_total=0, page_start="", page_end="", pages_docling=0, n_tables=0,
                   seconds=0, mode=a.mode, error="")
        try:
            try:
                p = pdf.download(url, ROOT / f"data/pdf/{a.fy}/{sym}.pdf")
                log.update(source="brsr", pdf_url_used=url)
            except Exception as e:
                log.update(status="download_failed", error=str(e)[:200])
                p = None
                try:  # fallback: full annual report from NSE's annual-reports API
                    from brsr import nse
                    ar = nse.annual_report_url(sym, a.fy)
                    if ar:
                        p = pdf.download(ar, ROOT / f"data/pdf/{a.fy}/{sym}_AR.pdf")
                        log.update(status="ok", error="", source="annual_report", pdf_url_used=ar)
                except Exception as e2:
                    log.update(error=(log["error"] + f" | AR: {e2}")[:200])
                    p = None
            if p:
                facts = pd.read_parquet(facts_all, filters=[("symbol", "==", sym)])
                src = {k: log.get(k, "") for k in ("source", "pdf_url_used")}
                df, log = pdf.extract(sym, p, a.mode, facts=facts if len(facts) else None, fy=a.fy,
                                      threads=threads, docling_all=a.docling_all)
                log.update(src)
                if df is not None:
                    df.to_parquet(dest, compression="zstd", index=False)
                    log["parquet_kb"] = dest.stat().st_size // 1024
        except Exception as e:
            log.update(status="error", error=f"{type(e).__name__}: {e}"[:200])
        print(log, flush=True)
        pd.DataFrame([log]).reindex(columns=LOG_COLS).to_csv(logf, mode="a", header=not logf.exists(), index=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fy", required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--symbols")
    ap.add_argument("--shard", default="0/1", help="i/n")
    ap.add_argument("--mode", default="fast", choices=["fast", "accurate"])
    ap.add_argument("--workers", type=int, default=2, help="processes; each uses 4//workers threads")
    ap.add_argument("--docling-all", action="store_true", help="old behaviour: Docling on every sliced page")
    a = ap.parse_args()
    i, n = map(int, a.shard.split("/"))
    fl = pd.read_csv(ROOT / f"data/filings_fy{a.fy}.csv")
    fl = fl[fl.pdf_url.astype(str).str.startswith("http")].drop_duplicates("symbol")
    if a.symbols:
        fl = fl[fl.symbol.isin(a.symbols.split(","))]
    if "rank" in fl:
        fl = fl.sort_values("rank")
    fl = fl.iloc[i::n]
    out = ROOT / f"data/pdfcells/{a.fy}"
    out.mkdir(parents=True, exist_ok=True)
    jobs = [(s, u) for s, u in zip(fl.symbol, fl.pdf_url) if not (out / f"{s}.parquet").exists()]
    if a.limit:
        jobs = jobs[:a.limit]
    w = max(1, min(a.workers, len(jobs)))
    a.workers = w
    parts = [jobs[k::w] for k in range(w)]
    if w == 1:
        work(parts[0], a, out / f"_log_{i}of{n}_w0.csv")
        return
    ctx = mp.get_context("spawn")
    ps = [ctx.Process(target=work, args=(parts[k], a, out / f"_log_{i}of{n}_w{k}.csv")) for k in range(w)]
    for p in ps:
        p.start()
    for p in ps:
        p.join()


if __name__ == "__main__":
    main()
