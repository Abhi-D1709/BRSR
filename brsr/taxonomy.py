"""SEBI BRSR XBRL taxonomy -> compact layout (taxonomy/layout.json): sections, ordered concept trees, labels, types.

Rebuild: python -m brsr.taxonomy   (reads taxonomy/Taxonomy_BRSR_*.zip, the package NSE publishes)
"""
from __future__ import annotations

import glob
import json
import os
import re
import zipfile
from functools import lru_cache

from lxml import etree

L = "http://www.xbrl.org/2003/linkbase"
X = "http://www.w3.org/1999/xlink"
XS = "http://www.w3.org/2001/XMLSchema"
XBRLI = "http://www.xbrl.org/2003/instance"
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "taxonomy")
LAYOUT = os.path.join(ROOT, "layout.json")

GROUPS = {10: "A", 11: "B", **{11 + i: f"P{i}" for i in range(1, 10)}}  # role code // 100 -> tab
GROUP_TITLES = {
    "A": "Section A: General disclosures",
    "B": "Section B: Management and process disclosures",
    "P1": "Principle 1: Ethics, transparency and accountability",
    "P2": "Principle 2: Sustainable and safe goods and services",
    "P3": "Principle 3: Employee well-being",
    "P4": "Principle 4: Stakeholder interests",
    "P5": "Principle 5: Human rights",
    "P6": "Principle 6: Environment",
    "P7": "Principle 7: Public and regulatory policy",
    "P8": "Principle 8: Inclusive growth and equitable development",
    "P9": "Principle 9: Consumer responsibility",
}


def _type(t: str | None) -> str:
    t = (t or "").split(":")[-1].lower()
    for k in ("textblock", "percent", "monetary", "decimal", "integer", "date", "boolean", "pure"):
        if k in t:
            return k
    return "text"


def build(zip_path: str | None = None) -> dict:
    zip_path = zip_path or sorted(glob.glob(os.path.join(ROOT, "Taxonomy_BRSR_*.zip")))[-1]
    z = zipfile.ZipFile(zip_path)
    name = lambda pat: next(n for n in z.namelist() if re.search(pat, n))
    xml = lambda pat: etree.fromstring(z.read(name(pat)))

    # roles: code + title
    roles = {}
    for rt in xml(r"roles-.*\.xsd$").iter(f"{{{L}}}roleType"):
        m = re.match(r"\[(\d+)\w?\]\s*(.*)", rt.findtext(f"{{{L}}}definition"))
        code = int(m.group(1))
        if code // 100 in GROUPS:
            roles[rt.get("roleURI").rsplit("/", 1)[-1]] = {"code": code, "title": m.group(2), "group": GROUPS[code // 100]}

    # element types / abstract / period
    types, abstract = {}, set()
    for el in xml(r"core/in-capmkt\.xsd$").iter(f"{{{XS}}}element"):
        n = el.get("name")
        types[n] = _type(el.get("type"))
        if el.get("abstract") == "true":
            abstract.add(n)
        if el.get("substitutionGroup", "").endswith(("dimensionItem",)):
            abstract.add(n)

    # labels (standard + other roles kept by short role name)
    labels = {}
    lab = xml(r"in-capmkt-lab\.xml$")
    for link in lab.iter(f"{{{L}}}labelLink"):
        loc = {l.get(f"{{{X}}}label"): l.get(f"{{{X}}}href").split("#")[1].split("_", 1)[1] for l in link.iter(f"{{{L}}}loc")}
        res = {}
        for lb in link.iter(f"{{{L}}}label"):
            res.setdefault(lb.get(f"{{{X}}}label"), []).append((lb.get(f"{{{X}}}role").rsplit("/", 1)[-1], (lb.text or "").strip()))
        for a in link.iter(f"{{{L}}}labelArc"):
            c = loc[a.get(f"{{{X}}}from")]
            for r, t in res.get(a.get(f"{{{X}}}to"), []):
                labels.setdefault(c, {})[r] = t

    # presentation trees
    trees = {}
    for pl in xml(r"-pre-.*\.xml$").iter(f"{{{L}}}presentationLink"):
        role = pl.get(f"{{{X}}}role").rsplit("/", 1)[-1]
        if role not in roles:
            continue
        loc = {l.get(f"{{{X}}}label"): l.get(f"{{{X}}}href").split("#")[1].split("_", 1)[1] for l in pl.iter(f"{{{L}}}loc")}
        kids, child = {}, set()
        for a in pl.iter(f"{{{L}}}presentationArc"):
            f, t = loc[a.get(f"{{{X}}}from")], loc[a.get(f"{{{X}}}to")]
            pref = (a.get("preferredLabel") or "").rsplit("/", 1)[-1] or None
            kids.setdefault(f, []).append((float(a.get("order") or 0), t, pref))
            child.add(t)

        def node(c, pref=None, seen=()):
            n = {"c": c}
            if pref and pref != "label":
                n["pl"] = pref
            ks = [node(k, p, seen + (c,)) for _, k, p in sorted(kids.get(c, [])) if k not in seen]
            if ks:
                n["k"] = ks
            return n

        trees[role] = [node(r) for r in kids if r not in child]

    used = set()

    def collect(ns):
        for n in ns:
            used.add(n["c"])
            collect(n.get("k", []))

    for t in trees.values():
        collect(t)
    lay = {
        "source": os.path.basename(zip_path),
        "groups": GROUP_TITLES,
        "roles": dict(sorted(roles.items(), key=lambda kv: kv[1]["code"])),
        "trees": trees,
        "labels": {c: labels.get(c, {}) for c in sorted(used)},
        "types": {c: types.get(c, "text") for c in sorted(used)},
        "abstract": sorted(c for c in used if c in abstract),
    }
    return lay


@lru_cache
def layout() -> dict:
    with open(LAYOUT, encoding="utf-8") as f:
        return json.load(f)


def label(concept: str, pref: str | None = None) -> str:
    labs = layout()["labels"].get(concept) or {}
    if pref and pref in labs:
        return labs[pref]
    if "label" in labs:
        return labs["label"]
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", concept).capitalize()  # concept not in taxonomy


if __name__ == "__main__":
    lay = build()
    with open(LAYOUT, "w", encoding="utf-8") as f:
        json.dump(lay, f, ensure_ascii=False, separators=(",", ":"))
    print(LAYOUT, len(lay["roles"]), "roles", len(lay["labels"]), "concepts")
