"""Pipeline: top-1000 universe -> NSE BRSR listing -> download XBRL -> data/facts_fy<FY>.parquet.

python tools/build.py                    # FY2024-25 and FY2025-26
python tools/build.py --fy 2025-26 --limit 20
Downloads are cached in data/xbrl/ (gitignored). Re-running only fetches what is missing.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from brsr import nse, universe, xbrl  # noqa: E402

DATA = "data"


def _norm(name: str) -> str:
    n = re.sub(r"[^a-z0-9 ]", " ", str(name).lower())
    n = re.sub(r"\b(limited|ltd|the|and|india|co|company|corporation|corp)\b", " ", n)
    return re.sub(r"\s+", "", n)


def listing() -> pd.DataFrame:
    recs = nse.list_filings("01-04-2024", date.today().strftime("%d-%m-%Y"))
    df = pd.DataFrame(recs)
    df["fy"] = df["fyFrom"].astype(str) + "-" + (df["fyTo"].astype(int) % 100).astype(str).str.zfill(2)
    df["symbol"] = df["symbol"].astype(str).str.upper().str.strip()
    for c in ("submissionDate", "revisionDate"):
        df[c + "_dt"] = pd.to_datetime(df[c].replace("-", None), format="%d-%b-%Y", errors="coerce")
    df["latest_dt"] = df[["submissionDate_dt", "revisionDate_dt"]].max(axis=1)
    return df


def select(uni: pd.DataFrame, lst: pd.DataFrame, fy: str) -> pd.DataFrame:
    """One row per top-1000 company: the latest filing for that FY (by symbol, else by company name)."""
    f = lst[(lst["fy"] == fy) & lst["xbrlFile"].notna()].sort_values("latest_dt")
    by_sym = f.drop_duplicates("symbol", keep="last").set_index("symbol")
    f = f.assign(key=f["companyName"].map(_norm))
    by_name = f.drop_duplicates("key", keep="last").set_index("key")
    rows = []
    for u in uni[uni["fy"] == fy].itertuples():
        rec, how = None, ""
        if u.symbol in by_sym.index:
            rec, how = by_sym.loc[u.symbol], "symbol"
        elif _norm(u.company) in by_name.index:
            rec, how = by_name.loc[_norm(u.company)], "name"
        rows.append({
            "fy": fy, "rank": u.rank, "symbol": u.symbol, "company": u.company, "mcap_cr": u.mcap_cr,
            "nse_symbol": None if rec is None else rec.name if how == "symbol" else rec["symbol"],
            "matched_by": how, "submitted": None if rec is None else rec["submissionDate"],
            "revised": None if rec is None else rec["revisionDate"],
            "xbrl_url": None if rec is None else rec["xbrlFile"],
            "pdf_url": None if rec is None else rec["attachmentFile"],
        })
    return pd.DataFrame(rows)


def fetch(row: dict) -> tuple[str, str]:
    path = os.path.join(DATA, "xbrl", row["fy"], row["symbol"] + ".xml")
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path, "cached"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        b = nse.get(row["xbrl_url"])
        if b"<" not in b[:200]:
            return "", "not XML"
        with open(path, "wb") as fh:
            fh.write(b)
        return path, "downloaded"
    except IOError as e:
        return "", f"download failed: {e}"[:200]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fy", nargs="+", default=["2024-25", "2025-26"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()

    uni_path = os.path.join(DATA, "universe.csv")
    uni = pd.read_csv(uni_path) if os.path.exists(uni_path) else pd.concat([universe.top(fy) for fy in a.fy])
    lst = listing()
    lst.drop(columns=[c for c in lst if c.endswith("_dt")]).to_csv(os.path.join(DATA, "nse_listing.csv"), index=False)

    for fy in a.fy:
        sel = select(uni, lst, fy)
        if a.limit:
            sel = sel.head(a.limit)
        todo = sel[sel["xbrl_url"].notna()].to_dict("records")
        with ThreadPoolExecutor(a.workers) as ex:
            got = dict(zip([r["symbol"] for r in todo], ex.map(fetch, todo)))
        frames, status = [], []
        for r in sel.to_dict("records"):
            path, st = got.get(r["symbol"], ("", "no XBRL filing on NSE"))
            n = 0
            if path:
                try:
                    facts = pd.DataFrame(xbrl.parse(open(path, "rb").read()))
                    facts.insert(0, "symbol", r["symbol"])
                    frames.append(facts)
                    n = len(facts)
                    st = "ok"
                except Exception as e:  # noqa: BLE001
                    st = f"parse failed: {e}"[:200]
            status.append({**r, "status": st, "facts": n})
        pd.DataFrame(status).to_csv(os.path.join(DATA, f"filings_fy{fy}.csv"), index=False)
        facts = pd.concat(frames, ignore_index=True)
        facts = facts.sort_values("symbol", kind="stable")  # small row groups by company: cheap filtered reads
        facts.to_parquet(os.path.join(DATA, f"facts_fy{fy}.parquet"), compression="zstd", index=False, row_group_size=50_000)
        s = pd.DataFrame(status)["status"].value_counts().to_dict()
        print(fy, s, len(facts), "facts")


if __name__ == "__main__":
    main()
