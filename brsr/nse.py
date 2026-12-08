"""NSE BRSR filing listing + download.

NOTE: www.nseindia.com sits behind Akamai and rejects most cloud/datacenter IPs.
Run this from a normal machine (home/office network). File downloads from
nsearchives.nseindia.com are generally not restricted.
"""
from __future__ import annotations

import os
import requests

BASE = "https://www.nseindia.com"
LIST_API = BASE + "/api/corporate-bussiness-sustainabilitiy"  # (sic) NSE's spelling
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": BASE + "/companies-listing/corporate-filings-bussiness-sustainabilitiy-reports",
}


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    s.get(HEADERS["Referer"], timeout=30)  # obtain cookies
    return s


_BULK: dict[str, list[dict]] = {}


def list_all(s: requests.Session | None = None, from_date: str | None = None, to_date: str | None = None) -> list[dict]:
    """Every BRSR filing NSE lists. Without dates: latest FY only (~1,300 records). With a submission-date
    range (dd-mm-yyyy), every FY filed in it (e.g. 01-04-2024..today -> FY 2023-24 to 2025-26)."""
    s = s or session()
    params = {"index": "equities"}
    if from_date:
        params.update(from_date=from_date, to_date=to_date)
    r = s.get(LIST_API, params=params, timeout=300)
    r.raise_for_status()
    d = r.json()
    return d.get("data", d) if isinstance(d, dict) else d


def use_listing(records: list[dict]) -> None:
    """Answer list_filings() from a bulk listing instead of one API call per symbol."""
    _BULK.clear()
    for rec in records:
        _BULK.setdefault(str(rec.get("symbol", "")).upper(), []).append(rec)


def list_filings(symbol: str, s: requests.Session | None = None, tries: int = 3) -> list[dict]:
    """BRSR filings for a symbol. NSE sometimes returns an empty list or 401 under load: retry."""
    import time
    if symbol.upper() in _BULK:
        return _BULK[symbol.upper()]
    s = s or session()
    data = []
    for i in range(tries):
        try:
            r = s.get(LIST_API, params={"index": "equities", "symbol": symbol.upper()}, timeout=30)
            r.raise_for_status()
            data = r.json()
            data = data.get("data", data) if isinstance(data, dict) else data
            if data:
                return data
        except (requests.RequestException, ValueError):
            pass
        time.sleep(2 * (i + 1))
        s.get(HEADERS["Referer"], timeout=30)  # refresh cookies
    return data


def _urls(rec: dict) -> tuple[str | None, str | None]:
    """Find the PDF and XBRL links in a filing record without relying on field names."""
    pdf = xml = None
    for v in rec.values():
        if not isinstance(v, str) or not v.startswith("http"):
            continue
        low = v.lower()
        if low.endswith(".xml") and not xml:
            xml = v
        elif low.endswith((".pdf", ".zip")) and not pdf:
            pdf = v
    return pdf, xml


def pick(filings: list[dict], fy: str | None) -> dict:
    """Latest filing, or the one for FY (e.g. '2025-26' -> fyFrom 2025)."""
    if fy:
        y1 = int(fy.split("-")[0])
        filings = [f for f in filings if str(f.get("fyFrom")) == str(y1)]
    if not filings:
        raise LookupError(f"no BRSR filing listed on NSE (FY {fy or 'latest'})")
    return filings[0]


def _get_archive(s: requests.Session, url: str) -> bytes:
    """Files live on either nsearchives.nseindia.com or .in; the listing's host is not reliable. A PDF that is
    truncated on one host is often complete on the other."""
    alts = [url, url.replace("nseindia.in/", "nseindia.com/"), url.replace("nseindia.com/", "nseindia.in/")]
    found = None
    for u in dict.fromkeys(alts):
        last = s.get(u, timeout=180)
        if last.ok:
            if not url.lower().endswith(".pdf") or (last.content.startswith(b"%PDF") and b"%%EOF" in last.content[-2048:]):
                return last.content
            found = found or last.content
    if found is not None:
        return found                                   # caller reports it as truncated / not a PDF
    raise FileNotFoundError(f"file missing on NSE archive (404 on .com and .in): {url}")


def download(symbol: str, fy: str | None, outdir: str, s: requests.Session | None = None) -> tuple[str, str, dict]:
    s = s or session()
    rec = pick(list_filings(symbol, s), fy)
    pdf_url, xml_url = _urls(rec)
    if not (pdf_url and xml_url):
        raise LookupError(f"filing record lacks PDF or XBRL link: {rec}")
    os.makedirs(outdir, exist_ok=True)
    paths = []
    for url in (pdf_url, xml_url):
        p = os.path.join(outdir, os.path.basename(url))
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            try:
                data = _get_archive(s, url)           # raises before any file is created
                if p.lower().endswith(".pdf"):
                    _check_pdf(data, url)
            except (FileNotFoundError, ValueError) as e:
                if not p.lower().endswith(".pdf"):
                    raise
                # BRSR PDF missing / broken on NSE: the annual report of the same FY usually contains the BRSR
                ar = annual_report(symbol, rec, outdir, s)
                if ar is None:
                    raise ValueError(f"{e}; no usable annual report on NSE either") from e
                rec = {**rec, "pdf_source": "annual report", "brsr_pdf_error": str(e)}
                paths.append(ar)
                continue
            with open(p, "wb") as fh:
                fh.write(data)
        paths.append(p)
    return paths[0], paths[1], rec


def _check_pdf(data: bytes, url: str) -> None:
    if not data.startswith(b"%PDF"):
        raise ValueError(f"not a PDF: {url}")
    if b"%%EOF" not in data[-2048:]:
        raise ValueError(f"truncated PDF on NSE archive (no %%EOF): {url}")


def annual_report(symbol: str, rec: dict, outdir: str, s: requests.Session) -> str | None:
    """Download the annual report (PDF, or the PDF inside a zip) for the filing's FY; None if not available.
    Existing AR_*.pdf in outdir is reused."""
    import glob
    import io
    import re
    import zipfile
    m = re.search(r"(20\d\d)", str(rec.get("fyFrom") or ""))
    if not m:
        return None
    fy_from = m.group(1)
    have = glob.glob(os.path.join(outdir, f"AR_*_{fy_from}_{int(fy_from) + 1}_*.pdf"))   # data/<SYM> holds all FYs
    if have:
        return have[0]
    try:
        lst = s.get(BASE + "/api/annual-reports", params={"index": "equities", "symbol": symbol}, timeout=60).json()
    except (requests.RequestException, ValueError):
        return None
    cands = [d for d in lst.get("data", []) if d.get("fileName") and d.get("fromYr") == fy_from]
    for d in cands[:2]:
        url = d["fileName"]
        try:
            data = _get_archive(s, url)
            if url.lower().endswith(".zip"):
                z = zipfile.ZipFile(io.BytesIO(data))
                pdfs = sorted((i for i in z.infolist() if i.filename.lower().endswith(".pdf")), key=lambda i: -i.file_size)
                if not pdfs:
                    continue
                data = z.read(pdfs[0])
            _check_pdf(data, url)
        except (FileNotFoundError, ValueError, zipfile.BadZipFile, requests.RequestException):
            continue
        p = os.path.join(outdir, "AR_" + re.sub(r"\.zip$", ".pdf", os.path.basename(url), flags=re.I).removeprefix("AR_"))
        with open(p, "wb") as fh:
            fh.write(data)
        return p
    return None
