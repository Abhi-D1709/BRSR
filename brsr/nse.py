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


AR_REFERER = BASE + "/companies-listing/corporate-filings-annual-reports"
_ar_session: requests.Session | None = None
_ar_last = 0.0


def annual_report_url(symbol: str, fy: str, tries: int = 3) -> str | None:
    """Annual-report PDF URL for a symbol/FY (e.g. '2025-26') from NSE's annual-reports API, else None. ~1 req/s.
    Retries on transient errors (the API sometimes answers empty/403 to a stale session)."""
    global _ar_session, _ar_last
    for k in range(tries):
        try:
            if _ar_session is None:
                _ar_session = requests.Session()
                _ar_session.headers.update({**HEADERS, "Referer": AR_REFERER})
                _ar_session.get(AR_REFERER, timeout=30)
            wait = 1.0 - (time.time() - _ar_last)
            if wait > 0:
                time.sleep(wait)
            _ar_last = time.time()
            r = _ar_session.get(BASE + "/api/annual-reports", params={"index": "equities", "symbol": symbol}, timeout=60)
            r.raise_for_status()
            d = r.json()
            rows = d.get("data", d) if isinstance(d, dict) else d
            y = str(int(fy[:4]))
            c = [x for x in rows if str(x.get("fromYr")) == y and str(x.get("fileName", "")).startswith("http")
                 and not str(x["fileName"]).lower().endswith(".zip")]
            if not c:
                return None
            def stamp(x):  # filename ends _ddmmyyyyhhmmss.pdf
                t = str(x["fileName"]).rsplit("_", 1)[-1].split(".")[0]
                return t[4:8] + t[2:4] + t[0:2] + t[8:] if len(t) == 14 and t.isdigit() else ""
            c.sort(key=stamp)
            return c[-1]["fileName"]
        except Exception:
            _ar_session = None
            time.sleep(2 * (k + 1))
    return None
