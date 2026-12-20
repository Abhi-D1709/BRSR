"""Lay out one company's XBRL facts in BRSR-format order, using the SEBI taxonomy's presentation tree.

blocks(facts, group) -> list of blocks for one tab (Section A, Section B, P1..P9):
  {"kind": "heading", "text", "level"}
  {"kind": "table",   "title", "df"}     # scalar questions or a dimensional table (rows x columns)
  {"kind": "text",    "title", "values": {period: text}}   # long narrative answers
"""
from __future__ import annotations

import json
import re

import pandas as pd

from .taxonomy import label, layout

# The first of these axes found in a table becomes its columns (as in the SEBI format); other axes become rows.
COL_AXES = ("BenefitsOfWellBeingAxis", "TrainingGivenToEmployeesAndWorkersAxis", "MinimumWagesAxis",
            "PrincipleAxis", "LocationAxis", "GenderAxis")
LONG_TEXT = 300                               # narrative answers longer than this are shown as text blocks
PERIOD_ORDER = {"CY": 0, "PY": 1, "PPY": 2}


def fy_label(fy: str, period: str) -> str:
    """'2025-26', 'PY' -> 'FY 2024-25'."""
    k = PERIOD_ORDER.get(period)
    if k is None:
        return period
    y = int(fy[:4]) - k
    return f"FY {y}-{str(y + 1)[2:]}"


def clean(text: str) -> str:
    return re.sub(r"\s*\[(abstract|member|table|line items|axis|text block)\]\s*$", "", text, flags=re.I).strip()


def _indian(x: float) -> str:
    neg, x = x < 0, abs(x)
    whole, _, frac = f"{x:.2f}".rstrip("0").rstrip(".").partition(".")
    head, tail = whole[:-3], whole[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    s = ",".join(parts + [tail]) if parts else tail
    return ("-" if neg else "") + s + ("." + frac if frac else "")


def fmt(v: str | None, concept: str | None = None) -> str:
    """Display form: Yes/No, percentages x100 with %, Indian digit grouping. Downloads keep raw values."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return ""
    v = str(v).strip().replace("\\n", "\n")
    if v in ("true", "false"):
        return "Yes" if v == "true" else "No"
    t = layout()["types"].get(concept or "")
    if t in ("percent", "integer", "decimal", "monetary"):
        try:
            x = float(v)
        except ValueError:
            return v
        if t == "percent":
            return f"{x * 100:.2f}".rstrip("0").rstrip(".") + "%"
        if abs(x) >= 1000:
            return _indian(x)
    return v


def _is_abstract(c: str) -> bool:
    return c.endswith(("Abstract", "Table", "LineItems", "Lineitems", "Axis", "Domain", "Member")) or c in _abstract()


_ABS: set | None = None


def _abstract() -> set:
    global _ABS
    if _ABS is None:
        _ABS = set(layout()["abstract"])
    return _ABS


def _li(c: str) -> bool:
    return c.lower().endswith("lineitems")


def _post(nodes: list, depth: int = 0, seen: set | None = None) -> list[tuple[str, int]]:
    """Ordered unique concepts, children before parents."""
    seen = set() if seen is None else seen
    out = []
    for n in nodes:
        if n["c"] in seen:
            continue
        seen.add(n["c"])
        out += _post(n.get("k", []), depth + 1, seen)
        out.append((n["c"], depth))
    return out


def _flat(nodes: list, depth: int = 0, seen: set | None = None) -> list[tuple[str, int]]:
    """Ordered unique concepts of a subtree with depth."""
    seen = set() if seen is None else seen
    out = []
    for n in nodes:
        if n["c"] not in seen:
            seen.add(n["c"])
            out.append((n["c"], depth))
        out += _flat(n.get("k", []), depth + 1, seen)
    return out


_B0, _B1 = "\u27e6", "\u27e7"   # badge markers inside cell text, replaced by badges_html() after HTML escaping
_BADGE = re.compile(_B0 + r"([MSN])\|([^" + _B1 + r"]*)" + _B1)


def badges_html(html: str) -> str:
    """Turn badge markers (in already-escaped table HTML) into small coloured badges with tooltips."""
    def sub(m):
        k, t = m.groups()
        if k == "M":
            return f'<span class="vb vb-ok" title="PDF {t}">\u2713</span>'
        if k == "S":
            return f'<span class="vb vb-err" title="PDF shows {t}">\u26a0</span>'
        return '<span class="vb vb-nf" title="Not found in PDF">?</span>'
    return _BADGE.sub(sub, html)


def strip_badges(text: str) -> str:
    return _BADGE.sub("", text)


class Company:
    """Facts of one filing, indexed by concept."""

    def __init__(self, facts: pd.DataFrame, fy: str, ver: pd.DataFrame | None = None):
        self.fy = fy
        self.ver = {}  # (concept, dims json, period) -> (status, page, pdf_value, ratio)
        if ver is not None and len(ver):
            for r in ver.itertuples(index=False):
                d = json.dumps(json.loads(r.dims), sort_keys=True) if r.dims else ""
                self.ver[(r.concept, d, r.period)] = (r.status, r.page, r.pdf_value, r.ratio)
        self.by = {}
        for r in facts.itertuples(index=False):
            dims = json.loads(r.dims) if r.dims else {}
            unit = r.unit if isinstance(r.unit, str) else None
            self.by.setdefault(r.concept, []).append((dims, r.period, r.value, unit))
        self.used: set[tuple] = set()

    def cell(self, v, c: str, dims, p: str) -> str:
        """fmt(v, c) plus a PDF-check badge marker (rendered by badges_html)."""
        if v is None or (isinstance(v, float) and pd.isna(v)):
            return ""
        return fmt(v, c) + self.badge(c, dims, p)

    def badge(self, c: str, dims, p: str) -> str:
        if not self.ver:
            return ""
        d = json.dumps(dims, sort_keys=True) if dims else ""
        st, page, pv, ratio = self.ver.get((c, d, p), (None,) * 4)
        pg = "" if page is None or pd.isna(page) else f"p.{int(page)}"
        if st == "MATCH":
            return f"{_B0}M|{pg}{_B1}"
        if st == "SCALE_ERROR":
            return f"{_B0}S|{pv:,.6g} (x{ratio:.3g}){_B1}"
        if st == "NOT_FOUND":
            return f"{_B0}N|{_B1}"
        return ""

    def scalar(self, c: str) -> dict:
        out = {}
        for dims, p, v, u in self.by.get(c, []):
            if not dims:
                out[p] = (v, u)
                self.used.add((c, ""))
        return out

    def dimensional(self, c: str, axes: set) -> list:
        out = []
        for dims, p, v, u in self.by.get(c, []):
            if dims and set(dims) <= axes:
                out.append((dims, p, v, u))
                self.used.add((c, json.dumps(dims, sort_keys=True)))
        return out


def _periods(ps) -> list[str]:
    return sorted(set(ps), key=lambda p: (PERIOD_ORDER.get(p, 9), p))


def _table(node: dict, li_nodes: list, co: Company, title: str) -> pd.DataFrame | None:
    axes = [k for k in (node or {}).get("k", []) if k["c"].endswith("Axis")]
    items = [c for c, _ in _flat(li_nodes) if not _is_abstract(c)]
    if not axes:  # table without a [Table] node in the presentation: take axes from the facts
        names = []
        for c in items:
            for dims, *_ in co.by.get(c, []):
                names += [a for a in dims if a not in names]
        axes = [{"c": a} for a in names]
    axis_names = {a["c"] for a in axes}
    members = {}  # axis -> ordered [(member, depth)]
    for a in axes:
        ms = [(m, d) for m, d in _flat(a.get("k", [])) if not m.endswith("Domain") or d == 0]
        if a["c"] not in COL_AXES:  # rows: parts before their total, as in the SEBI format (D, E, then D+E)
            ms = _post(a.get("k", []))
        members[a["c"]] = ms
    recs = []
    for c in items:
        for dims, p, v, u in co.dimensional(c, axis_names):
            recs.append((c, dims, p, v, u))
    if not recs:
        return None

    col_name = next((c for c in COL_AXES if c in axis_names), None)
    row_axes = [a for a in axes if a["c"] != col_name]
    col_axes = [a for a in axes if a["c"] == col_name]
    periods = _periods(r[2] for r in recs)
    multi_p = len(periods) > 1

    def mlabel(axis: str, m: str) -> str:
        ms = members.get(axis, [])
        if len(ms) > 1 and (m, 0) in ms:
            return "Total"
        if m in layout()["labels"]:
            return re.sub(r"^Principle\s*(\d)$", r"P\1", clean(label(m)))
        t = re.search(r"(\d+)$", m)
        return t.group(1) if t else m

    def morder(axis: str, m: str):
        ms = [x for x, _ in members.get(axis, [])]
        if m in ms:
            return (0, ms.index(m), "")
        t = re.search(r"(\d+)$", m)
        return (1, int(t.group(1)) if t else 0, m)  # typed members: ...Domain1, ...Domain2

    units = {}
    for c, dims, p, v, u in recs:
        if u and u != "pure":
            units.setdefault(c, set()).add(u)

    def ilabel(c):
        u = units.get(c)
        lab = clean(label(c))
        if col_axes and len(items) > 1:  # "Male · Number of employees ..." -> "Male · No."
            lab = re.sub(r"^(Number|Percentage)\b.*", lambda m: "No." if m.group(1) == "Number" else "%", lab)
        return lab + (f" ({'/'.join(sorted(u))})" if u and len(u) == 1 else "")

    cells = {}
    if not row_axes:  # e.g. Section B: questions as rows, P1..P9 as columns
        for c, dims, p, v, u in recs:
            col = " · ".join([fy_label(co.fy, p)] * multi_p + [mlabel(a["c"], dims.get(a["c"], "")) for a in col_axes if a["c"] in dims])
            cells.setdefault((items.index(c), ilabel(c)), {})[col] = co.cell(v, c, dims, p)
        cols_order = []
        for p in periods:
            for a in col_axes:
                for m, _ in members[a["c"]]:
                    col = " · ".join([fy_label(co.fy, p)] * multi_p + [mlabel(a["c"], m)])
                    cols_order.append(col)
        df = pd.DataFrame.from_dict(cells, orient="index")
        df = df.sort_index()
        df.index = [i[1] for i in df.index]
        df = df[[c for c in dict.fromkeys(cols_order) if c in df.columns] + [c for c in df.columns if c not in cols_order]]
        df.index.name = "Disclosure"
        return df.reset_index()

    single_item = len({r[0] for r in recs}) == 1
    for c, dims, p, v, u in recs:
        rkey = tuple(morder(a["c"], dims.get(a["c"], "")) for a in row_axes)
        rlab = tuple(mlabel(a["c"], dims[a["c"]]) if a["c"] in dims else "Total" for a in row_axes)
        parts = [fy_label(co.fy, p)] * multi_p
        parts += [mlabel(a["c"], dims[a["c"]]) for a in col_axes if a["c"] in dims]
        if not single_item or not parts:
            parts.append(ilabel(c))
        ckey = (PERIOD_ORDER.get(p, 9), tuple(morder(a["c"], dims.get(a["c"], "")) for a in col_axes), items.index(c))
        cells.setdefault((rkey, rlab), {})[(ckey, " · ".join(parts))] = co.cell(v, c, dims, p)
    df = pd.DataFrame.from_dict(cells, orient="index").sort_index()
    df = df[sorted(df.columns)]
    df.columns = [c[1] for c in df.columns]
    names = [clean(label(a["c"])) for a in row_axes]
    df.index = pd.MultiIndex.from_tuples([i[1] for i in df.index], names=names) if len(names) > 1 else [i[1][0] for i in df.index]
    if len(names) == 1:
        df.index.name = names[0]
    df = df.reset_index()
    if single_item and title:
        pass
    return df


def blocks(facts: pd.DataFrame, fy: str, group: str, ver: pd.DataFrame | None = None) -> tuple[list[dict], Company]:
    lay = layout()
    co = Company(facts, fy, ver)
    out: list[dict] = []
    pending: list[tuple[str, dict]] = []  # scalar questions waiting to be emitted as one table

    def flush():
        if not pending:
            return
        periods = _periods(p for _, _, vals in pending for p in vals)
        rows = []
        for cpt, lab, vals in pending:
            row = {"Disclosure": lab}
            for p in periods:
                v, u = vals.get(p, (None, None))
                row[fy_label(fy, p)] = co.cell(v, cpt, "", p)
            units = {u for v, u in vals.values() if u and u != "pure"}
            row["Unit"] = "/".join(sorted(units))
            rows.append(row)
        df = pd.DataFrame(rows)
        if not df["Unit"].astype(bool).any():
            df = df.drop(columns="Unit")
        out.append({"kind": "table", "title": "", "df": df})
        pending.clear()

    def walk(n: dict, depth: int):
        c, kids = n["c"], n.get("k", [])
        tables = [k for k in kids if k["c"].endswith("Table")]
        li = [k for k in kids if _li(k["c"])]
        if c.endswith("Table"):
            tables, kids = [n], []
        if li and not tables:
            tables = [None]
        if tables:
            flush()
            title = clean(label(c))
            mark = len(out)
            if depth > 0 and not c.endswith("Table"):
                out.append({"kind": "heading", "text": title, "level": depth})
            for t in tables:
                li_t = li or [k for k in (t or {}).get("k", []) if _li(k["c"])]
                df = _table(t, li_t, co, title)
                if df is not None:
                    out.append({"kind": "table", "title": "", "df": df})
            for k in kids:
                if not (k["c"].endswith("Table") or _li(k["c"])):
                    walk(k, depth + 1)
            flush()
            if len(out) == mark + 1 and out[mark]["kind"] == "heading":
                del out[mark]
            return
        if _is_abstract(c):
            flush()
            if depth > 0:  # depth 0 = the tab's own title
                out.append({"kind": "heading", "text": clean(label(c)), "level": depth})
            for k in kids:
                walk(k, depth + 1)
            flush()
            return
        vals = co.scalar(c)
        if vals:
            if lay["types"].get(c) == "textblock" or any(len(str(v)) > LONG_TEXT for v, _ in vals.values()):
                flush()
                out.append({"kind": "text", "title": clean(label(c)),
                            "values": {fy_label(fy, p): fmt(v) for p, (v, _) in sorted(vals.items(), key=lambda x: PERIOD_ORDER.get(x[0], 9))}})
            else:
                pending.append((c, clean(label(c)), vals))
        for k in kids:
            walk(k, depth + 1)

    roles = [r for r, m in lay["roles"].items() if m["group"] == group]
    main = [r for r in roles if lay["roles"][r]["code"] % 100 == 0 or group == "B"]
    for r in main:
        for n in lay["trees"].get(r, []):
            walk(n, 0)
    flush()
    # detail roles: only what the main tree did not show
    for r in roles:
        if r in main:
            continue
        before = len(co.used)
        mark = len(out)
        for n in lay["trees"].get(r, []):
            walk(n, 1)
        flush()
        if len(co.used) == before:
            del out[mark:]
    return _prune(out), co


def _prune(out: list[dict]) -> list[dict]:
    """Drop headings with nothing under them (before the next heading of the same or higher level)."""
    keep = []
    for i, b in enumerate(out):
        if b["kind"] == "heading":
            has = False
            for nb in out[i + 1:]:
                if nb["kind"] == "heading" and nb["level"] <= b["level"]:
                    break
                if nb["kind"] != "heading":
                    has = True
                    break
            if not has:
                continue
        keep.append(b)
    return keep


def concept_groups() -> dict[str, str]:
    """concept -> first group (tab) whose tree contains it."""
    lay = layout()
    out = {}
    for r, m in lay["roles"].items():
        for c, _ in _flat(lay["trees"].get(r, [])):
            out.setdefault(c, m["group"])
    return out


def unshown(facts: pd.DataFrame, co_used: set) -> pd.DataFrame:
    keys = list(zip(facts["concept"], facts["dims"]))
    return facts[[k not in co_used for k in keys]]
