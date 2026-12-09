"""NSE: market-cap rankings, BRSR filing listing, file download (public endpoints only)."""
from __future__ import annotations

import time

import requests

BASE = "https://www.nseindia.com"
LIST_API = BASE + "/api/corporate-bussiness-sustainabilitiy"  # (sic) NSE's spelling
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": BASE + "/companies-listing/corporate-filings-bussiness-sustainabilitiy-reports",
}


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    s.get(HEADERS["Referer"], timeout=30)  # cookies
    return s


def list_filings(from_date: str, to_date: str, s: requests.Session | None = None) -> list[dict]:
    """Every BRSR filing submitted between two dates (dd-mm-yyyy), all FYs."""
    s = s or session()
    r = s.get(LIST_API, params={"index": "equities", "from_date": from_date, "to_date": to_date}, timeout=300)
    r.raise_for_status()
    d = r.json()
    return d.get("data", d) if isinstance(d, dict) else d


def get(url: str, s: requests.Session | None = None, tries: int = 4) -> bytes:
    """Download with retries; NSE archives switch between .com and .in hosts."""
    s = s or requests.Session()
    urls = [url]
    for a, b in ((".nseindia.in/", ".nseindia.com/"), (".nseindia.com/", ".nseindia.in/")):
        if a in url:
            urls.append(url.replace(a, b))
    err = None
    for i in range(tries):
        for u in urls:
            try:
                r = s.get(u, headers={"User-Agent": HEADERS["User-Agent"]}, timeout=120)
                if r.status_code == 200 and r.content:
                    return r.content
                err = f"HTTP {r.status_code}"
            except requests.RequestException as e:
                err = str(e)
        time.sleep(2 * (i + 1))
    raise IOError(f"{url}: {err}")
