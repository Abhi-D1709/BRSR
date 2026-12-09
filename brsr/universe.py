"""Which companies must file BRSR in a given FY: top 1,000 NSE-listed companies by market cap.

SEBI LODR Reg 3(2): until FY2024-25 the ranking was market cap as at 31 March of the previous FY; from
FY2025-26 it is the average market cap of 1 July-31 December of the year before the FY starts (LODR amendment,
Dec 2024). NSE publishes both rankings (nseindia.com > Regulations > Listing compliance > Market capitalisation).
"""
from __future__ import annotations

import io
import os

import pandas as pd

from . import nse

RANKINGS = {  # FY of the BRSR -> NSE ranking file used for applicability
    "2024-25": ("Market cap as on 28-Mar-2024",
                "https://nsearchives.nseindia.com/web/sites/default/files/inline-files/MCAP28032024.xlsx"),
    "2025-26": ("Average market cap 1-Jul-2024 to 31-Dec-2024",
                "https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Average%20MCAP_July2024ToDecember%202024%20%281%29.xlsx"),
    "2026-27": ("Average market cap 1-Jul-2025 to 31-Dec-2025",
                "https://nsearchives.nseindia.com//web/mediaattachment/2026-01/Average_MCAP_July2025ToDecember2025_20260102201101.xlsx"),
}
TOP_N = 1000


def ranking(fy: str) -> pd.DataFrame:
    """Full NSE ranking for an FY: rank, symbol, company, mcap_lakh, basis."""
    basis, url = RANKINGS[fy]
    df = pd.read_excel(io.BytesIO(nse.get(url)), header=0)
    df = df.iloc[:, :4]
    df.columns = ["rank", "symbol", "company", "mcap_lakh"]
    df = df[pd.to_numeric(df["rank"], errors="coerce").notna()].copy()
    df["rank"] = df["rank"].astype(int)
    df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
    df["company"] = df["company"].astype(str).str.strip()
    df["mcap_cr"] = (pd.to_numeric(df["mcap_lakh"], errors="coerce") / 100).round(2)
    df["fy"], df["basis"] = fy, basis
    return df[["fy", "rank", "symbol", "company", "mcap_cr", "basis"]]


def top(fy: str, n: int = TOP_N) -> pd.DataFrame:
    return ranking(fy).nsmallest(n, "rank")


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "data/universe.csv"
    df = pd.concat([top(fy) for fy in ("2024-25", "2025-26")])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    df.to_csv(out, index=False)
    print(out, df.groupby("fy").size().to_dict())
