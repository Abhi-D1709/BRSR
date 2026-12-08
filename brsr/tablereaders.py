"""Independent readers of the BRSR Q20 employees/workers table, and consensus reconciliation with XBRL.

  struct   - tagged-PDF logical structure (pdfinfo -struct-text): Table/TR/TD cells
  docling  - IBM Docling layout + TableFormer on the table pages
  anchored - pdfplumber word coordinates; column x-positions learnt from XBRL values found on the page

All three produce a stream of ("text", str) / ("row", [cells]) items; map_stream() turns it into
{(row_key, col): value} for our 12 rows x 5 columns.
"""
from __future__ import annotations

import math
import re
import subprocess

from . import engine, fontfix, units
from .sections import workforce as W

COLS = ["Total", "Male/Number", "Male/Pct", "Female/Number", "Female/Pct"]
START = re.compile(W.EMP, re.I)
STOP = re.compile(r"participation\s*/?\s*inclusion|turnover\s+rate", re.I)


# ---------------------------------------------------------------- cell -> number
def cell_value(s: str):
    s = (s or "").strip()
    if not s:
        return "EMPTY"
    if re.fullmatch(r"[-–—]+|nil|na|n\.?a\.?|not applicable", s, re.I):
        return 0.0
    s2 = re.sub(r"(?<=\d)\s*%$", "", s).replace("%", "")
    p = units.parse_number(s2)
    return None if p is None else p[1]


def is_num(s: str) -> bool:
    v = cell_value(s)
    return v is not None and v != "EMPTY"


# ---------------------------------------------------------------- stream -> table cells
def _kind(label: str):
    l = label.lower()
    if re.search(r"other[\s-]+than[\s-]+permanent|contractual|non[\s-]*permanent|temporary", l):
        return "OtherThanPermanent"
    if re.search(r"\btotal\b", l):
        return "Total"
    if re.search(r"\bpermanent\b", l):
        return "Permanent"
    return None


def _ctx(text: str, cur):
    l = text.lower()
    da = re.search(r"differently[\s-]*abled|disab", l)
    if re.search(r"\bemployees?\b", l) and not re.search(r"\bworkers?\b", l):
        return "DAEmp" if da else "Emp"
    if re.search(r"\bworkers?\b", l) and not re.search(r"\bemployees?\b", l):
        return "DAWrk" if da else "Wrk"
    if da:  # "Differently abled employees and workers" heading
        return "DAEmp"
    return cur


def map_stream(items) -> dict:
    """items: ("text", s) | ("row", [cells]). Returns {(row_key, col): value} for the first Q20 table set."""
    out, ctx, started, total_last = {}, None, False, False
    region, dup = [], False
    for kind, x in items:
        if started:
            region.append(x if kind == "text" else " ".join(x))
        if kind == "text":
            if not started and START.search(x):
                started, ctx = True, "Emp"
            elif started and STOP.search(x):
                break
            elif started and len(x) < 120:
                ctx = _ctx(x, ctx)
            continue
        cells = [c.strip() for c in x]
        joined = " ".join(cells)
        if not started:
            # the Q20 heading is sometimes untagged / outside the table: its Male/Female header row starts it too
            if START.search(joined) or (re.search(r"\bmale\b", joined, re.I) and re.search(r"\bfemale\b", joined, re.I)):
                started, ctx = True, "Emp"
            else:
                continue
        if STOP.search(joined):
            break
        nums = [c for c in cells if is_num(c)]
        labels = [c for c in cells if c and not is_num(c) and re.search(r"[a-z]{3}", c, re.I)]
        label = " ".join(labels)
        if not nums or not _kind(label):
            if label:  # header / sub-heading row
                if re.search(r"female.*total", label, re.I) and not re.search(r"total.*male", label, re.I):
                    total_last = True
                ctx = _ctx(label, ctx)
            continue
        k = _kind(label)
        pre = _ctx(label, ctx) if k == "Total" else ctx
        if pre is None:
            continue
        # value cells: everything after the label cell (keeps empty cells / dashes in place)
        li = max(i for i, c in enumerate(cells) if c in labels)
        vals = [cell_value(c) for c in cells[li + 1:]]
        vals = [v for v in vals if v is not None]
        vals = [0.0 if v == "EMPTY" else v for v in vals]
        if len(vals) < 3:
            continue
        order = COLS[1:] + COLS[:1] if total_last else COLS
        key = f"{pre}_{k}"
        if any(kk[0] == key for kk in out):
            dup = dup or key.startswith(("Emp_", "Wrk_"))
            continue  # first occurrence wins
        for c, v in zip(order, vals):
            out[(key, c)] = v
    # a second copy of the table that is a different scope (shore / fleet staff, India / overseas, standalone /
    # consolidated): the XBRL may hold their sum, so a single table cannot correct it
    if dup and re.search(r"shore|fleet|floating|seafar|offshore|overseas|consolidated|standalone|subsidiar",
                         " ".join(region), re.I):
        out[("_meta", "repeated")] = 1.0
    return out


# ---------------------------------------------------------------- 1. tagged structure
def struct_items(pdf: str):
    txt = subprocess.run(["pdfinfo", "-struct-text", pdf], capture_output=True, timeout=600).stdout.decode("utf-8", "replace")
    items, row, cell, in_row_depth = [], None, None, None
    para = []
    for line in txt.splitlines():
        ind = len(line) - len(line.lstrip())
        s = line.strip()
        if row is not None and ind <= in_row_depth and not s.startswith('"'):
            if cell is not None:
                row.append(" ".join(cell))
            items.append(("row", row))
            row, cell = None, None
        if re.match(r"^TR\b", s):
            if para:
                items.append(("text", " ".join(para)))
                para = []
            row, cell, in_row_depth = [], None, ind
        elif row is not None and re.match(r"^T[DH]\b", s):
            if cell is not None:
                row.append(" ".join(cell))
            cell = []
        elif s.startswith('"') and s.endswith('"'):
            t = fontfix.decode(s[1:-1])
            if row is not None and cell is not None:
                cell.append(t)
            elif row is None:
                para.append(t)
        elif row is None and re.match(r"^(P|H\d?|Table|L|LI|Sect|Div)\b", s) and para:
            items.append(("text", " ".join(para)))
            para = []
    if row is not None:
        if cell is not None:
            row.append(" ".join(cell))
        items.append(("row", row))
    if para:
        items.append(("text", " ".join(para)))
    return items


# ---------------------------------------------------------------- page location
_HINT_PAGE: dict = {}


def table_pages(pdf: str) -> list[int]:
    """0-based page indexes holding Q20 (hint page and the next one); falls back to the parser's page."""
    pages = engine.page_texts(pdf)
    for i, t in enumerate(pages):
        if START.search(t):
            return [i, i + 1] if i + 1 < len(pages) else [i]
    p = _HINT_PAGE.get(pdf)
    return [p - 1, p] if p and p < len(pages) else ([p - 1] if p else [])


# ---------------------------------------------------------------- 2. docling
_CONV = None


def docling_items(pdf: str):
    global _CONV
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions
    pages = table_pages(pdf)
    if not pages:
        return []
    if _CONV is None:
        opts = PdfPipelineOptions(do_ocr=False, do_table_structure=True)
        _CONV = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    res = _CONV.convert(pdf, page_range=(pages[0] + 1, pages[-1] + 1))
    doc, items = res.document, []
    from docling_core.types.doc import TableItem, TextItem
    for it, _ in doc.iterate_items():
        if isinstance(it, TableItem):
            g = it.data.grid
            for r in g:
                items.append(("row", [fontfix.decode(c.text or "") for c in r]))
        elif isinstance(it, TextItem):
            items.append(("text", fontfix.decode(it.text or "")))
    return items


# ---------------------------------------------------------------- 3. XBRL-anchored geometry
def anchored_items(pdf: str, xbrl: dict):
    """Lines of words with x positions; numbers assigned to columns whose x-centres are learnt from XBRL values."""
    import pdfplumber
    pages = table_pages(pdf)
    if not pages:
        return []
    lines = []  # (text, [(x_center, token)])
    with pdfplumber.open(pdf) as doc:
        for pi in pages:
            words = doc.pages[pi].dedupe_chars().extract_words(keep_blank_chars=False, x_tolerance=1.5)
            words.sort(key=lambda w: (round(w["top"] / 3), w["x0"]))
            cur, top = [], None
            for w in words:
                if top is not None and abs(w["top"] - top) > 3:
                    lines.append(cur)
                    cur = []
                top = w["top"] if not cur else top
                cur.append(w)
            if cur:
                lines.append(cur)
    # first pass: label lines via the stream mapper's own logic -> which tokens match XBRL, per column
    xs = {c: [] for c in COLS}
    parsed = []
    for ln in lines:
        toks = [(0.5 * (w["x0"] + w["x1"]), fontfix.decode(w["text"])) for w in ln]
        parsed.append(toks)
    items = [("text", " ".join(t for _, t in toks)) for toks in parsed]
    # locate rows with the stream mapper on plain text (to get row keys per line)
    keyed = _keys_for_lines(items)
    for (i, key) in keyed:
        for c in COLS:
            x = xbrl.get((key, c))
            if x is None:
                continue
            for xc, t in parsed[i]:
                v = cell_value(t)
                if isinstance(v, float) and x and abs(v - x) <= 0.51 * max(1, abs(x) * 0.0001) + (0.6 if c.endswith("Pct") else 0):
                    xs[c].append(xc)
                    break
    cx = {c: sorted(v)[len(v) // 2] for c, v in xs.items() if v}
    if len(cx) < 3:
        return []
    out = []
    for (i, key) in keyed:
        row = {}
        for xc, t in parsed[i]:
            v = cell_value(t)
            if v is None or v == "EMPTY":
                continue
            c = min(cx, key=lambda c: abs(cx[c] - xc))
            gap = min(abs(cx[a] - cx[b]) for a in cx for b in cx if a != b) if len(cx) > 1 else 50
            if abs(cx[c] - xc) <= gap / 2 and c not in row:
                row[c] = v
        out.append((key, row))
    return out


def _keys_for_lines(items):
    """(line index, row key) for label lines inside the Q20 region."""
    res, ctx, started = [], None, False
    for i, (_, x) in enumerate(items):
        if not started:
            if START.search(x):
                started, ctx = True, "Emp"
            continue
        if STOP.search(x):
            break
        label = re.sub(r"[\d.,%()\-–—]+", " ", x)
        k = _kind(label) if re.search(r"\d", x) else None
        if not k:
            if len(x) < 120:
                ctx = _ctx(x, ctx)
            continue
        pre = _ctx(label, ctx) if k == "Total" else ctx
        key = f"{pre}_{k}"
        if pre and all(kk != key for _, kk in res):
            res.append((i, key))
    return res


def anchored(pdf: str, xbrl: dict) -> dict:
    out = {}
    for key, row in anchored_items(pdf, xbrl):
        for c, v in row.items():
            out[(key, c)] = v
    return out


# ---------------------------------------------------------------- reconciliation
ROWS_ONLY = lambda d: {k: v for k, v in d.items() if k[0] != "_meta"}


def consistent(cells: dict) -> dict:
    """Keep only rows whose own figures add up (Total = Male + Female (+ small other-gender gap), % = count/Total)."""
    keep = {}
    for row in {k[0] for k in cells if k[0] != "_meta"}:
        g = lambda c: cells.get((row, c))
        T, M, F = g("Total"), g("Male/Number"), g("Female/Number")
        if None in (T, M, F) or not (-0.5 <= T - M - F <= max(1, 0.01 * T)):
            continue
        ok = True
        for p, n in (("Male/Pct", M), ("Female/Pct", F)):
            P = g(p)
            if P is not None and ((T > 0 and abs(P - 100 * n / T) > 1.5) or (T == 0 and P > 0)):
                ok = False
        if ok:
            keep.update({(row, c): cells[(row, c)] for c in COLS if (row, c) in cells})
    return keep


def _eq(a, b, col) -> bool:
    if a is None or b is None or a != a or b != b:
        return False
    return abs(a - b) <= (1.01 if col.endswith("Pct") else 0.5)


def _note(r, s):
    r["note"] = (r["note"] + "; " if r["note"] else "") + s


def reconcile(recs: list[dict], pdf: str) -> None:
    """Re-decide workforce cells from independent table readers.

    verified  : any reader (current parser, tagged structure, Docling, word coordinates) finds the XBRL value
    corrected : >= 2 independent readings agree on the same different value: two table readers (structure, Docling,
                coordinates; rows that add up only), or one table reader plus the line parser
    otherwise : keep XBRL, status PDF_UNCONFIRMED (readings differ but are not confirmed) or PDF_NOT_FOUND
    """
    by = {(r["row"], r["col"]): r for r in recs}
    xb = {k: r["xbrl_value"] for k, r in by.items()}
    pg = [r["pdf_page"] for r in recs if r["status"] == "MATCH" and r.get("pdf_page")]
    if pg:
        _HINT_PAGE[pdf] = max(set(pg), key=pg.count)
    if all(r["status"] in ("MATCH", "NOT_REPORTED") for r in recs):
        return                                            # everything already confirmed: no need for heavier readers
    # the line parser's own reading counts as one vote (never enough on its own)
    readers, repeated = {"parser": {k: r["pdf_value"] for k, r in by.items()
                                    if r["pdf_value"] is not None and r["status"] != "PDF_NOT_FOUND"}}, False
    try:
        d = map_stream(struct_items(pdf))
        repeated |= ("_meta", "repeated") in d
        readers["structure"] = consistent(d)
    except Exception:  # noqa: BLE001
        pass
    try:
        readers["coordinates"] = consistent(anchored(pdf, xb))
    except Exception:  # noqa: BLE001
        pass
    unconfirmed = [k for k, r in by.items() if r["status"] not in ("MATCH", "NOT_REPORTED")
                   and not any(_eq(rd.get(k), xb[k], k[1]) for n, rd in readers.items() if n != "parser")]
    if unconfirmed:
        try:
            d = map_stream(docling_items(pdf))
            repeated |= ("_meta", "repeated") in d
            readers["docling"] = consistent(d)
        except Exception:  # noqa: BLE001
            pass
    for k, r in by.items():
        x = xb[k]
        reads = {n: rd[k] for n, rd in readers.items() if k in rd}
        if r["status"] == "MATCH" or (r["status"] == "NOT_REPORTED" and not reads):
            continue
        conf = [n for n, v in reads.items() if _eq(v, x, k[1]) and n != "parser"]
        if conf:
            if r["status"] != "MATCH" and r["pdf_raw"] is not None:
                r["note"] = re.sub(r"diff=[^;]*;?\s*", "", r["note"] or "").strip("; ")
                _note(r, f"line parser had read {r['pdf_raw']}")
            r.update(status="MATCH", final_value=x, pdf_value=x, pdf_raw=f"{x:g}" if x is not None else None, confidence="high")
            _note(r, "XBRL value confirmed by " + "/".join(conf) + " reader")
            continue
        agree = None
        for n, v in reads.items():
            same = [m for m, u in reads.items() if _eq(u, v, k[1])]
            if len(same) >= 2:
                agree = (v, same)
                break
        if agree and not repeated:
            v, same = agree
            st = "XBRL_MISSING" if x is None else "MISMATCH"
            if x and v and any(math.isclose(x / v, 10 ** e, rel_tol=0.02) for e in (1, 2, 3, 5, 6, 7, -1, -2, -3, -5, -6, -7)):
                st = "SCALE_ERROR"
            r.update(status=st, final_value=v, pdf_value=v, pdf_raw=f"{v:g}", confidence="high")
            _note(r, f"PDF value confirmed by {len(same)} independent table readers ({'/'.join(same)})")
        elif reads or r["status"] in ("MISMATCH", "MISTAGGED", "SCALE_ERROR", "UNIT_MISMATCH", "XBRL_MISSING"):
            if x is None:
                continue                                  # nothing better than the single PDF reading
            seen = "; ".join(f"{n} {v:g}" for n, v in reads.items())
            r.update(status="PDF_UNCONFIRMED", final_value=x, confidence="low")
            _note(r, ("PDF shows several copies of this table (e.g. shore/fleet staff); " if repeated else "")
                  + f"PDF readings differ from XBRL but are not confirmed ({seen or 'parser ' + str(r['pdf_raw'])}); XBRL kept")
