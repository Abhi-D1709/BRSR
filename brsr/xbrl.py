"""Generic XBRL instance parser -> flat list of facts with resolved contexts/units."""
from __future__ import annotations

from dataclasses import dataclass, field
from lxml import etree

XBRLI = "http://www.xbrl.org/2003/instance"
XBRLDI = "http://xbrl.org/2006/xbrldi"


@dataclass
class Fact:
    concept: str                 # local name, e.g. MedianRemuneration...
    prefix: str                  # namespace prefix, e.g. in-capmkt
    value: str
    context_id: str
    unit: str | None
    decimals: str | None
    period_start: str | None
    period_end: str | None       # end date or instant
    dims: dict = field(default_factory=dict)  # axis local name -> member local name / typed value

    @property
    def signature(self) -> str:
        """Lower-cased concept + dimension members, used for pattern matching."""
        return " ".join([self.concept, *self.dims.keys(), *self.dims.values()]).lower()

    def as_float(self) -> float | None:
        try:
            return float(self.value.replace(",", "").strip())
        except (ValueError, AttributeError):
            return None


def _local(qname: str) -> str:
    return qname.split(":", 1)[-1]


def parse(path: str) -> list[Fact]:
    tree = etree.parse(path, etree.XMLParser(huge_tree=True, recover=True))
    root = tree.getroot()

    contexts = {}
    for ctx in root.iter(f"{{{XBRLI}}}context"):
        p = ctx.find(f"{{{XBRLI}}}period")
        start = p.findtext(f"{{{XBRLI}}}startDate")
        end = p.findtext(f"{{{XBRLI}}}endDate") or p.findtext(f"{{{XBRLI}}}instant")
        dims = {}
        for m in ctx.iter(f"{{{XBRLDI}}}explicitMember"):
            dims[_local(m.get("dimension"))] = _local((m.text or "").strip())
        for m in ctx.iter(f"{{{XBRLDI}}}typedMember"):
            dims[_local(m.get("dimension"))] = "".join(m.itertext()).strip()
        contexts[ctx.get("id")] = (start, end, dims)

    units = {}
    for u in root.iter(f"{{{XBRLI}}}unit"):
        measures = [_local((m.text or "").strip()) for m in u.iter(f"{{{XBRLI}}}measure")]
        units[u.get("id")] = "/".join(measures)

    facts = []
    for el in root:
        if not isinstance(el.tag, str) or el.get("contextRef") is None:
            continue
        ns, local = el.tag[1:].split("}", 1)
        start, end, dims = contexts.get(el.get("contextRef"), (None, None, {}))
        facts.append(Fact(
            concept=local,
            prefix=el.prefix or ns,
            value=(el.text or "").strip(),
            context_id=el.get("contextRef"),
            unit=units.get(el.get("unitRef")),
            decimals=el.get("decimals"),
            period_start=start,
            period_end=end,
            dims=dims,
        ))
    return facts


def current_period_end(facts: list[Fact]) -> str | None:
    """Reporting-year end = latest period end present in the filing."""
    ends = [f.period_end for f in facts if f.period_end]
    return max(ends) if ends else None
