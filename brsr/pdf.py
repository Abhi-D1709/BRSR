"""BRSR PDF -> cells DataFrame (download, slice, Docling tables, PyMuPDF text lines). Heavy deps imported lazily."""
from __future__ import annotations

import re
import time
from pathlib import Path

import pandas as pd

from . import nse

COLS = ["symbol", "page", "source", "table", "row", "col", "text", "row_label", "col_header", "reader"]
_NUM = re.compile(r"\d[\d,]*\.?\d*")
_DIGIT = re.compile(r"\d")
_conv = {}


def truncated(data: bytes) -> bool:
    """NSE sometimes serves a PDF cut short (Linearized /L = real size). Such files open with 0 pages."""
    m = re.search(rb"/Linearized\s+[\d.]+\s*/L\s+(\d+)", data[:2048])
    return bool(m) and len(data) < int(m.group(1))


def download(url: str, path: Path) -> Path:
    if path.exists() and path.stat().st_size and truncated(path.read_bytes()):
        path.unlink()
    if not path.exists() or path.stat().st_size == 0:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = nse.get(url, tries=3)
        if truncated(data):  # the other NSE host sometimes holds a longer copy
            alt = url.replace(".nseindia.in/", ".nseindia.com/") if ".nseindia.in/" in url else url.replace(".nseindia.com/", ".nseindia.in/")
            try:
                d2 = nse.get(alt, tries=2)
                data = d2 if len(d2) > len(data) else data
            except IOError:
                pass
        if not data.lstrip()[:5].startswith(b"%PDF"):
            raise IOError("not a PDF")
        if truncated(data):
            raise IOError(f"truncated PDF ({len(data)} bytes)")
        path.write_bytes(data)
    return path


_SEC_A = re.compile(r"SECTION\s*A\b", re.I)
_GEN_DISC = re.compile(r"GENERAL\s+DISCLOSURES", re.I)
_GEN_DISC_LOOSE = re.compile(r"GENERAL\s+DIS(?:C?LOS)", re.I)  # singular, and the typo DISLOSURES
_CIN_ENTITY = re.compile(r"Corporate\s+Identity\s+Number.{0,60}?of\s+the\s+(?:Listed\s+)?Entity", re.I | re.S)
_NAME_ENTITY = re.compile(r"Name\s+of\s+the\s+(?:Listed\s+)?Entity", re.I)
_P9 = re.compile(r"PRINCIPLE\s*9", re.I)
_P9_Q1 = re.compile(r"respond\s+to\s+consumer\s+complaints", re.I)
_P9_HEAD = re.compile(r"^\s*PRINCIPLE\s*9\s*[:\-\u2013.]?\s*\n?\s*Businesses", re.I | re.M)
SCAN_CHARS = 40  # a page with fewer text-layer characters is treated as scanned (image only)


def slice_texts(txt: list[str]) -> tuple[int | None, int | None, str]:
    """1-based inclusive (start, end) of the BRSR section from per-page text, or (None, None, reason)."""
    n = len(txt)
    a = next((i for i, t in enumerate(txt) if _SEC_A.search(t) and _GEN_DISC.search(t)), None)
    if a is None:
        a = next((i for i, t in enumerate(txt) if _SEC_A.search(t) and _GEN_DISC_LOOSE.search(t)), None)
    # fallback / correction: the first 3 rows of Section A (CIN + name of the listed entity) are on the real first page
    b = next((i for i, t in enumerate(txt) if _CIN_ENTITY.search(t) and _NAME_ENTITY.search(t)), None)
    start = a if a is not None else b
    if a is not None and b is not None and b - a > 10:
        start = b  # `a` was a contents/index page far before the real section
    if start is None:
        # small file without headings: accept as a whole only if it still looks like a BRSR (not e.g. an AGM notice)
        looks = any(_P9.search(t) for t in txt) and any(re.search(r"Business\s+Responsibility", t, re.I) for t in txt)
        return (1, n, "ok") if n <= 120 and looks else (None, None, "no_brsr_section")
    last = [i for i in range(start, n) if _P9.search(txt[i])]
    end = min(n - 1, (last[-1] if last else start) + 1)
    if not last:  # no "Principle 9" heading text (e.g. "P9" shorthand): use Principle 9's first essential indicator
        c9 = [i for i in range(start, n) if _P9_Q1.search(txt[i])]
        end = min(n - 1, c9[-1] + 2) if c9 else end
    heads = [i for i in range(start, n) if _P9_HEAD.search(txt[i])]
    if heads and end - start > 100:  # implausibly long: later stray mentions (GRI index, cross-references)
        end = min(n - 1, heads[-1] + 1)
    return start + 1, end + 1, "ok"


def slice_pages(doc) -> tuple[int | None, int | None, str]:
    n = len(doc)
    txt = [doc[i].get_text() for i in range(n)]
    if sum(len(t) for t in txt) < 200 * max(1, min(n, 5)):
        return None, None, "scanned"
    return slice_texts(txt)


_ocr_eng = None


def ocr_page_texts(doc, idxs, zoom: float = 1.4) -> dict[int, str]:
    """Cheap low-resolution RapidOCR of the given 0-based pages -> plain text (only used to locate headings)."""
    global _ocr_eng
    import logging
    import numpy as np
    import fitz
    if _ocr_eng is None:
        logging.getLogger("RapidOCR").setLevel(logging.ERROR)
        from rapidocr import RapidOCR
        _ocr_eng = RapidOCR()
    out = {}
    for i in idxs:
        pm = doc[i].get_pixmap(matrix=fitz.Matrix(zoom, zoom), colorspace=fitz.csGRAY)
        r = _ocr_eng(np.frombuffer(pm.samples, np.uint8).reshape(pm.h, pm.w))
        out[i] = "\n".join(r.txts) if r.txts else ""
    return out


def converter(mode: str = "fast", threads: int = 4, ocr: bool = False):
    if (mode, threads, ocr) not in _conv:
        import warnings
        warnings.filterwarnings("ignore")
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import AcceleratorOptions, PdfPipelineOptions, TableFormerMode
        from docling.document_converter import DocumentConverter, PdfFormatOption
        o = PdfPipelineOptions(do_ocr=ocr, do_table_structure=True, generate_page_images=False,
                               generate_picture_images=False, do_picture_classification=False,
                               do_picture_description=False, do_code_enrichment=False,
                               do_formula_enrichment=False, images_scale=1.0)
        o.table_structure_options.mode = TableFormerMode[mode.upper()]
        if ocr:  # RapidOCR (onnxruntime, CPU): OCRs only bitmap regions lacking a text layer
            from docling.datamodel.pipeline_options import RapidOcrOptions
            o.ocr_options = RapidOcrOptions(backend="onnxruntime", scale=2.0)
        o.accelerator_options = AcceleratorOptions(num_threads=threads, device="cpu")
        _conv[(mode, threads, ocr)] = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=o)})
    return _conv[(mode, threads, ocr)]


def _clean(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def table_cells(symbol: str, result) -> tuple[list[dict], int]:
    rows, nt = [], 0
    for ti, T in enumerate(result.document.tables):
        if not T.prov:
            continue
        page = T.prov[0].page_no
        cells = T.data.table_cells
        nt += 1
        hdr: dict[int, list[tuple[int, str]]] = {}
        for c in cells:
            if c.column_header and _clean(c.text):
                for j in range(c.start_col_offset_idx, c.end_col_offset_idx):
                    hdr.setdefault(j, []).append((c.start_row_offset_idx, _clean(c.text)))
        flat = {}
        for j, v in hdr.items():
            out = []
            for _, t in sorted(v):
                if t not in out:
                    out.append(t)
            flat[j] = " | ".join(out)
        label: dict[int, str] = {}
        for c in sorted(cells, key=lambda c: (c.start_row_offset_idx, c.start_col_offset_idx)):
            if _clean(c.text) and not c.column_header:
                label.setdefault(c.start_row_offset_idx, _clean(c.text))
        for c in cells:
            t = _clean(c.text)
            if not t:
                continue
            r, j = c.start_row_offset_idx, c.start_col_offset_idx
            if c.column_header:
                ch = flat.get(j, "")
                rl = ""
            else:
                if not _DIGIT.search(t):
                    continue
                ch, rl = flat.get(j, ""), label.get(r, "")
            rows.append(dict(symbol=symbol, page=page, source="table", table=1000 + ti, row=r, col=j, text=t,
                             row_label=rl, col_header=ch, reader="docling"))
    return rows, nt


def text_lines(symbol: str, doc, a: int, b: int) -> list[dict]:
    rows = []
    for p in range(a, b + 1):
        for ln, line in enumerate(doc[p - 1].get_text().splitlines()):
            t = _clean(line)
            if t and _DIGIT.search(t):
                rows.append(dict(symbol=symbol, page=p, source="text", table=-1, row=ln, col=0, text=t,
                                 row_label="", col_header="", reader="pymupdf"))
    return rows


def pymupdf_tables(symbol: str, doc, a: int, b: int) -> tuple[list[dict], set[int]]:
    """PyMuPDF find_tables -> cells (same shape as Docling's). Also returns pages with an unsplit (<2 col) table."""
    rows, bad, ti = [], set(), 0
    for p in range(a, b + 1):
        try:
            tabs = doc[p - 1].find_tables().tables
        except Exception:
            continue
        for T in tabs:
            data = T.extract()
            ncol = max((len(r) for r in data), default=0)
            if ncol < 2 or len(data) < 2:
                bad.add(p)
                continue
            hdr_rows = 1
            if len(data) > 2 and not any(_DIGIT.search(_clean(c)) and not re.fullmatch(r"\(?[^\w]*\d{4}(-\d{2,4})?\)?", _clean(c))
                                         for c in data[1]):
                hdr_rows = 2
            flat = {}
            for j in range(ncol):
                out = []
                for r in data[:hdr_rows]:
                    t = _clean(r[j]) if j < len(r) else ""
                    if t and t not in out:
                        out.append(t)
                flat[j] = " | ".join(out)
            for ri, r in enumerate(data):
                cells = [_clean(c) for c in r]
                label = next((c for c in cells if re.search(r"[A-Za-z]{2}", c)), "") if ri >= hdr_rows else ""
                for j, t in enumerate(cells):
                    if not t:
                        continue
                    if ri >= hdr_rows and not _DIGIT.search(t):
                        continue
                    rows.append(dict(symbol=symbol, page=p, source="table", table=ti, row=ri, col=j, text=t,
                                     row_label=label, col_header=flat[j] if ri >= hdr_rows else "", reader="pymupdf"))
            ti += 1
    return rows, bad


def _tables_proc(path, symbol, a, b, q):
    import fitz
    q.put(pymupdf_tables(symbol, fitz.open(path), a, b))


def safe_pymupdf_tables(path, symbol: str, a: int, b: int):
    """pymupdf_tables in a child process: MuPDF can segfault on some damaged pages. On a crash every page is
    reported as 'bad' so that Docling reads them all."""
    import multiprocessing as mp
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    p = ctx.Process(target=_tables_proc, args=(str(path), symbol, a, b, q))
    p.start()
    try:
        res = q.get(timeout=600)
    except Exception:
        res = None
    p.join(10)
    if p.is_alive():
        p.kill()
    return res if res is not None else ([], set(range(a, b + 1)))


def _unmatched_pages(symbol, fy, rows, doc, a, b, facts):
    """Pages (>=6 numeric tokens) likely holding facts that are still NOT_FOUND, chosen by keyword overlap."""
    from . import verify
    res = verify.verify_company(symbol, facts, pd.DataFrame(rows, columns=COLS), fy, "ok")
    nf = res[res.status == "NOT_FOUND"]
    pages = {}
    for p in range(a, b + 1):
        t = doc[p - 1].get_text()
        pages[p] = (len(_NUM.findall(t)), set(re.findall(r"[a-z]{3,}", t.lower())))
    sel = set()
    for r in nf.itertuples(index=False):
        fw = {w.lower() for w in verify.fact_words(r.concept, r.dims)}
        if not fw:
            continue
        sc = sorted(((len(fw & w) / len(fw), p) for p, (n, w) in pages.items() if n >= 6), reverse=True)[:3]
        sel |= {p for s_, p in sc if s_ >= 0.5}
    return sel


def _runs(pages):
    out = []
    for p in sorted(pages):
        if out and p == out[-1][1] + 1:
            out[-1][1] = p
        else:
            out.append([p, p])
    return out


def docling_text_lines(symbol: str, result) -> list[dict]:
    """Non-table text of a Docling result (OCR'd pages have no PyMuPDF text layer) as 'text' cells."""
    rows = []
    for ti, T in enumerate(result.document.texts):
        if not T.prov:
            continue
        for ln, line in enumerate(str(T.text).splitlines()):
            t = _clean(line)
            if t and _DIGIT.search(t):
                rows.append(dict(symbol=symbol, page=T.prov[0].page_no, source="text", table=-1, row=ti * 100 + ln, col=0,
                                 text=t, row_label="", col_header="", reader="docling-ocr"))
    return rows


def extract(symbol: str, pdf_path: Path, mode: str = "fast", facts: pd.DataFrame | None = None, fy: str = "",
            threads: int = 4, docling_all: bool = False) -> tuple[pd.DataFrame | None, dict]:
    """Text-first: PyMuPDF tables+lines, then Docling only on pages still unexplained. Returns (cells|None, log).
    Scanned pages (almost no text layer) are OCR'd (RapidOCR): cheaply for slicing big PDFs, fully (Docling) in the BRSR range."""
    import fitz
    t0 = time.time()
    log = dict(symbol=symbol, status="ok", pages_total=0, page_start="", page_end="", pages_docling=0, n_tables=0,
               seconds=0, mode=mode, error="")
    doc = fitz.open(pdf_path)
    n = log["pages_total"] = len(doc)
    if n == 0:
        log["status"] = "bad_pdf"
        log["error"] = "0 pages (truncated or corrupt)"
        return None, log
    txt = [doc[i].get_text() for i in range(n)]
    scanned = {i for i, t in enumerate(txt) if len(t.strip()) < SCAN_CHARS}
    ocr_txt: dict[int, str] = {}
    blank = [i for i in scanned if not doc[i].get_images()]  # no text AND no image: damaged/truncated file, not a scan
    if n > 5 and len(blank) > 0.5 * n:
        log["status"] = "bad_pdf"
        log["error"] = f"{len(blank)}/{n} pages are blank (truncated or corrupt)"
        return None, log
    if scanned and n > 120:  # slicing needs text: cheap low-res OCR of the textless pages
        ocr_txt = ocr_page_texts(doc, sorted(scanned))
        txt = [ocr_txt.get(i, t) for i, t in enumerate(txt)]
    a, b, st = slice_texts(txt) if (n > 120 or len(scanned) < n) else (1, n, "ok")
    if a is None:
        log["status"] = st
        return None, log
    log["page_start"], log["page_end"] = a, b
    rows, bad = safe_pymupdf_tables(pdf_path, symbol, a, b)
    rows += text_lines(symbol, doc, a, b)
    ocr_sel = {i + 1 for i in scanned if a <= i + 1 <= b}
    if ocr_txt:  # skip pages that OCR shows have (almost) no numbers
        ocr_sel = {p for p in ocr_sel if len(_NUM.findall(ocr_txt.get(p - 1, ""))) >= 6}
    if ocr_sel:
        log["mode"] = f"{mode}+ocr"
    txtp = {p: doc[p - 1].get_text() for p in range(a, b + 1)}
    if docling_all or facts is None:
        sel = set(range(a, b + 1))
    else:
        sel = _unmatched_pages(symbol, fy, rows, doc, a, b, facts) | bad
    sel &= {p for p in range(a, b + 1) if len(_NUM.findall(txtp[p])) >= 6}
    sel -= ocr_sel
    log["pages_docling"] = len(sel) + len(ocr_sel)
    nt = len({r["table"] for r in rows if r["source"] == "table"})
    for pages, ocr in ((sel, False), (ocr_sel, True)):
        for x, y in _runs(pages):
            res = converter(mode, threads, ocr).convert(str(pdf_path), page_range=(x, y))
            r2, n2 = table_cells(symbol, res)
            rows += r2
            nt += n2
            if ocr:
                rows += docling_text_lines(symbol, res)
    log["n_tables"] = nt
    log["seconds"] = round(time.time() - t0, 1)
    df = pd.DataFrame(rows, columns=COLS)
    for c in ("page", "table", "row", "col"):
        df[c] = df[c].astype("int32")
    return df.drop_duplicates().reset_index(drop=True), log
