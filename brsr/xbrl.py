"""BRSR XBRL instance -> flat facts (concept, dims, period label, value, unit, decimals)."""
from __future__ import annotations

import json
from collections import Counter
from datetime import date

from lxml import etree

XBRLI = "http://www.xbrl.org/2003/instance"
XBRLDI = "http://xbrl.org/2006/xbrldi"
SKIP_NS = ("http://www.xbrl.org/2003/linkbase",)


def _local(q: str) -> str:
    return q.split(":", 1)[-1]


def _year_back(d: str, k: int) -> str:
    y, m, dd = map(int, d.split("-"))
    try:
        return date(y - k, m, dd).isoformat()
    except ValueError:  # 29 Feb
        return date(y - k, m, 28).isoformat()


def parse(data: bytes) -> list[dict]:
    root = etree.fromstring(data, etree.XMLParser(huge_tree=True, recover=True))
    ctx = {}
    for c in root.iter(f"{{{XBRLI}}}context"):
        p = c.find(f"{{{XBRLI}}}period")
        start = p.findtext(f"{{{XBRLI}}}startDate")
        end = p.findtext(f"{{{XBRLI}}}endDate") or p.findtext(f"{{{XBRLI}}}instant")
        dims = {}
        for m in c.iter(f"{{{XBRLDI}}}explicitMember"):
            dims[_local(m.get("dimension"))] = _local((m.text or "").strip())
        for m in c.iter(f"{{{XBRLDI}}}typedMember"):
            dims[_local(m.get("dimension"))] = "".join(m.itertext()).strip()
        ctx[c.get("id")] = (start, (end or "").strip(), dims)
    units = {}
    for u in root.iter(f"{{{XBRLI}}}unit"):
        units[u.get("id")] = "/".join(_local((m.text or "").strip()) for m in u.iter(f"{{{XBRLI}}}measure"))

    facts = []
    for el in root:
        if not isinstance(el.tag, str) or el.get("contextRef") is None:
            continue
        start, end, dims = ctx.get(el.get("contextRef"), (None, "", {}))
        val = (el.text or "").strip() if len(el) == 0 else etree.tostring(el, method="text", encoding="unicode").strip()
        facts.append({
            "concept": el.tag.split("}", 1)[-1],
            "dims": json.dumps(dims, sort_keys=True) if dims else "",
            "start": start, "end": end,
            "value": val,
            "unit": units.get(el.get("unitRef")),
            "decimals": el.get("decimals"),
        })
    _label_periods(facts)
    return facts


def _label_periods(facts: list[dict]) -> None:
    """period = CY / PY / PPY relative to the reporting year's end date, else the end date itself."""
    fy_end = next((f["value"] for f in facts if f["concept"] == "DateOfEndOfFinancialYear" and f["value"]), None)
    if not fy_end:
        ends = Counter(f["end"] for f in facts if f["start"])
        fy_end = ends.most_common(1)[0][0] if ends else ""
    names = {fy_end: "CY"}
    if fy_end:
        names[_year_back(fy_end, 1)] = "PY"
        names[_year_back(fy_end, 2)] = "PPY"
    for f in facts:
        f["period"] = names.get(f["end"], f["end"])
