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


def download(url: str, path: Path) -> Path:
    if not path.exists() or path.stat().st_size == 0:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = nse.get(url, tries=3)
        if not data.lstrip()[:5].startswith(b"%PDF"):
            raise IOError("not a PDF")
        path.write_bytes(data)
    return path


def slice_pages(doc) -> tuple[int | None, int | None, str]:
    """1-based inclusive (start, end) of the BRSR section, or (None, None, reason)."""
    n = len(doc)
    txt = [doc[i].get_text() for i in range(n)]
    if sum(len(t) for t in txt) < 200 * max(1, min(n, 5)):
        return None, None, "scanned"
    start = next((i for i, t in enumerate(txt)
                  if re.search(r"SECTION\s*A", t, re.I) and re.search(r"GENERAL\s+DISCLOSURES", t, re.I)), None)
    if start is None:
        return (1, n, "ok") if n <= 120 else (None, None, "no_brsr_section")
    last = [i for i in range(start, n) if re.search(r"PRINCIPLE\s*9", txt[i], re.I)]
    end = min(n - 1, (last[-1] if last else start) + 1)
    return start + 1, end + 1, "ok"


def converter(mode: str = "fast", threads: int = 4):
    if (mode, threads) not in _conv:
        import warnings
        warnings.filterwarnings("ignore")
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import AcceleratorOptions, PdfPipelineOptions, TableFormerMode
        from docling.document_converter import DocumentConverter, PdfFormatOption
        o = PdfPipelineOptions(do_ocr=False, do_table_structure=True, generate_page_images=False,
                               generate_picture_images=False, do_picture_classification=False,
                               do_picture_description=False, do_code_enrichment=False,
                               do_formula_enrichment=False, images_scale=1.0)
        o.table_structure_options.mode = TableFormerMode[mode.upper()]
        o.accelerator_options = AcceleratorOptions(num_threads=threads, device="cpu")
        _conv[(mode, threads)] = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=o)})
    return _conv[(mode, threads)]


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


def extract(symbol: str, pdf_path: Path, mode: str = "fast", facts: pd.DataFrame | None = None, fy: str = "",
            threads: int = 4, docling_all: bool = False) -> tuple[pd.DataFrame | None, dict]:
    """Text-first: PyMuPDF tables+lines, then Docling only on pages still unexplained. Returns (cells|None, log)."""
    import fitz
    t0 = time.time()
    log = dict(symbol=symbol, status="ok", pages_total=0, page_start="", page_end="", pages_docling=0, n_tables=0,
               seconds=0, mode=mode, error="")
    doc = fitz.open(pdf_path)
    log["pages_total"] = len(doc)
    a, b, st = slice_pages(doc)
    if a is None:
        log["status"] = st
        return None, log
    log["page_start"], log["page_end"] = a, b
    rows, bad = pymupdf_tables(symbol, doc, a, b)
    rows += text_lines(symbol, doc, a, b)
    if docling_all or facts is None:
        sel = set(range(a, b + 1))
    else:
        sel = _unmatched_pages(symbol, fy, rows, doc, a, b, facts) | bad
    sel &= {p for p in range(a, b + 1) if len(_NUM.findall(doc[p - 1].get_text())) >= 6}
    log["pages_docling"] = len(sel)
    nt = len({r["table"] for r in rows if r["source"] == "table"})
    for x, y in _runs(sel):
        res = converter(mode, threads).convert(str(pdf_path), page_range=(x, y))
        r2, n2 = table_cells(symbol, res)
        rows += r2
        nt += n2
    log["n_tables"] = nt
    log["seconds"] = round(time.time() - t0, 1)
    df = pd.DataFrame(rows, columns=COLS)
    for c in ("page", "table", "row", "col"):
        df[c] = df[c].astype("int32")
    return df.drop_duplicates().reset_index(drop=True), log
