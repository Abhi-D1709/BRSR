"""BRSR XBRL explorer — top 1,000 NSE companies by market cap.  streamlit run app.py"""
from __future__ import annotations

import io
import json
import os
import re

import pandas as pd
import streamlit as st

from brsr import view
from brsr.taxonomy import GROUP_TITLES, label, layout

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
st.set_page_config(page_title="BRSR XBRL explorer", layout="wide")
st.markdown("""<style>
.brsr-wrap {max-height: 520px; overflow: auto; margin-bottom: 1rem; border: 1px solid #e3e6ea; border-radius: 4px}
.brsr-wrap table {border-collapse: collapse; font-size: 0.83rem; width: 100%}
.brsr-wrap th {position: sticky; top: 0; background: #eef2f7; color: #1f3a5f; text-align: left; vertical-align: bottom;
  padding: 4px 6px; border: 1px solid #d5dbe3; font-weight: 600; min-width: 70px}
.brsr-wrap td {padding: 3px 6px; border: 1px solid #e3e6ea; vertical-align: top; white-space: pre-wrap}
.brsr-wrap td:first-child {font-weight: 500; min-width: 220px}
.brsr-wrap tr:nth-child(even) td {background: #fafbfc}
</style>""", unsafe_allow_html=True)


# ---------- data ----------
@st.cache_data
def fys() -> list[str]:
    return sorted((re.search(r"fy(\d{4}-\d{2})", f).group(1) for f in os.listdir(DATA) if f.startswith("facts_fy")), reverse=True)


@st.cache_data
def filings(fy: str) -> pd.DataFrame:
    return pd.read_csv(os.path.join(DATA, f"filings_fy{fy}.csv"))


@st.cache_data(max_entries=2)
def facts(fy: str) -> pd.DataFrame:
    return pd.read_parquet(os.path.join(DATA, f"facts_fy{fy}.parquet"))


@st.cache_data(max_entries=40)
def company_facts(fy: str, symbol: str) -> pd.DataFrame:
    return pd.read_parquet(os.path.join(DATA, f"facts_fy{fy}.parquet"), filters=[("symbol", "==", symbol)])


@st.cache_data(max_entries=200)
def company_blocks(fy: str, symbol: str, group: str):
    f = company_facts(fy, symbol)
    bl, co = view.blocks(f, fy, group)
    return bl, co.used


@st.cache_data
def concept_groups() -> dict:
    return view.concept_groups()


def dims_label(d: str) -> str:
    if not d:
        return ""
    out = []
    for ax, m in json.loads(d).items():
        if m in layout()["labels"]:
            m = view.clean(label(m))
        else:
            t = re.search(r"(\d+)$", m)
            m = f"#{t.group(1)}" if t else m
        out.append(f"{view.clean(label(ax))}: {m}")
    return "; ".join(out)


@st.cache_data
def labelled(fy: str, symbols: tuple | None, groups: tuple) -> pd.DataFrame:
    """Long table for downloads: one row per XBRL value, with section, question label, dimension labels."""
    f = facts(fy) if symbols is None else facts(fy)[facts(fy)["symbol"].isin(symbols)]
    cg = concept_groups()
    f = f.assign(section=f["concept"].map(lambda c: cg.get(c, "Other")))
    f = f[f["section"].isin(groups)]
    meta = filings(fy).set_index("symbol")[["rank", "company"]]
    f = f.join(meta, on="symbol")
    dl = {d: dims_label(d) for d in f["dims"].unique()}
    cl = {c: view.clean(label(c)) for c in f["concept"].unique()}
    return pd.DataFrame({
        "fy": fy, "rank": f["rank"], "symbol": f["symbol"], "company": f["company"], "section": f["section"],
        "disclosure": f["concept"].map(cl), "breakdown": f["dims"].map(dl),
        "period": f["period"].map(lambda p: view.fy_label(fy, p)), "value": f["value"], "unit": f["unit"],
        "xbrl_element": f["concept"], "xbrl_dimensions": f["dims"],
    })


# ---------- rendering ----------
def html_table(df: pd.DataFrame) -> str:
    return '<div class="brsr-wrap">' + df.to_html(index=False, na_rep="", escape=True, border=0) + "</div>"


def render(fy: str, symbol: str, group: str) -> None:
    bl, used = company_blocks(fy, symbol, group)
    if not bl:
        st.info("No XBRL values for this part of the report.")
    for b in bl:
        if b["kind"] == "heading":
            lvl = b["level"]
            st.markdown(("#### " if lvl <= 1 else "##### " if lvl == 2 else "**") + b["text"] + ("**" if lvl > 2 else ""))
        elif b["kind"] == "table":
            st.markdown(html_table(b["df"]), unsafe_allow_html=True)
        else:
            with st.expander(b["title"]):
                for p, v in b["values"].items():
                    st.caption(p)
                    st.text(v)
    # values the taxonomy layout did not place (other taxonomy versions, misplaced tags)
    f = company_facts(fy, symbol)
    cg = concept_groups()
    rest = view.unshown(f[f["concept"].map(lambda c: cg.get(c, "A")) == group], used)
    if len(rest):
        with st.expander(f"Other values filed for this section ({len(rest)})"):
            st.dataframe(pd.DataFrame({
                "Disclosure": rest["concept"].map(lambda c: view.clean(label(c))),
                "Breakdown": rest["dims"].map(dims_label),
                "Period": rest["period"].map(lambda p: view.fy_label(fy, p)),
                "Value": rest["value"], "Unit": rest["unit"]}), hide_index=True, use_container_width=True)


# ---------- navigation (left) ----------
if not fys():
    st.error("No data yet: run python tools/build.py")
    st.stop()
PAGES = {"cov": "Coverage", "A": "Section A · General disclosures", "B": "Section B · Management & process",
         **{f"P{i}": f"P{i} · " + GROUP_TITLES[f"P{i}"].split(": ", 1)[1] for i in range(1, 10)},
         "cmp": "Compare companies", "dl": "Download data"}
st.sidebar.markdown("### BRSR XBRL explorer")
page = st.sidebar.radio("View", list(PAGES), format_func=lambda k: (" " if k.startswith("P") else "") + PAGES[k],
                        label_visibility="collapsed", index=1)
st.sidebar.caption("P1–P9 = Section C principles")

# ---------- FY + company (top) ----------
c_fy, c_co, c_info = st.columns([1, 3, 2])
fy = c_fy.selectbox("Financial year", fys(), format_func=lambda f: f"FY {f}")
fl = filings(fy)
ok = fl[fl["status"] == "ok"]
basis = pd.read_csv(os.path.join(DATA, "universe.csv")).query("fy == @fy")["basis"].iloc[0]
opts = ok.sort_values("rank").set_index("symbol")
pick = c_co.selectbox("Company (rank by market cap)", opts.index.tolist(),
                      format_func=lambda s: f"{int(opts.loc[s, 'rank'])}. {opts.loc[s, 'company']} ({s})")
row = opts.loc[pick]
c_info.markdown(
    f"<div style='padding-top:1.9rem'>Rank {int(row['rank'])} · ₹{row['mcap_cr']:,.0f} cr · filed {row['submitted']}"
    + (f" (rev. {row['revised']})" if str(row["revised"]) not in ("-", "nan") else "")
    + f" · <a href='{row['pdf_url']}'>PDF</a> · <a href='{row['xbrl_url']}'>XBRL</a></div>", unsafe_allow_html=True)
st.caption(f"Top 1,000 NSE companies by {basis} · {len(ok)} XBRL filings found. Values exactly as filed in the XBRL "
           "(not yet checked against the PDF); percentages shown ×100.")
if page in GROUP_TITLES:
    one = labelled(fy, (pick,), tuple(["A", "B"] + [f"P{i}" for i in range(1, 10)] + ["Other"]))
    h1, h2 = st.columns([5, 1])
    h1.subheader(GROUP_TITLES[page] if page.startswith("P") else PAGES[page])
    h2.download_button(f"⬇ {pick} CSV", one.to_csv(index=False).encode(), f"BRSR_{pick}_FY{fy}.csv", "text/csv")
    render(fy, pick, page)

if page == "cov":
    c1, c2, c3 = st.columns(3)
    c1.metric("Companies in top 1,000", len(fl))
    c2.metric("XBRL found & parsed", len(ok))
    c3.metric("Missing on NSE", int((fl["status"] != "ok").sum()))
    st.caption("Missing = no BRSR XBRL on NSE for this FY (may be filed on BSE only, filed late, or symbol changed).")
    show = st.radio("Show", ["All", "Missing only"], horizontal=True)
    tab = fl if show == "All" else fl[fl["status"] != "ok"]
    st.dataframe(tab[["rank", "symbol", "company", "mcap_cr", "status", "submitted", "revised", "facts", "pdf_url", "xbrl_url"]],
                 hide_index=True, use_container_width=True,
                 column_config={"mcap_cr": st.column_config.NumberColumn("Mcap (₹ cr)", format="%.0f"),
                                "pdf_url": st.column_config.LinkColumn("PDF", display_text="PDF"),
                                "xbrl_url": st.column_config.LinkColumn("XBRL", display_text="XBRL")})

if page == "cmp":
    st.caption("One disclosure across all companies.")
    c1, c2 = st.columns([1, 3])
    g = c1.selectbox("Section", list(GROUP_TITLES), format_func=lambda k: GROUP_TITLES[k], key="cmp_g")
    allf = facts(fy)
    cg = concept_groups()
    cands = [c for c in layout()["types"] if cg.get(c) == g and layout()["types"][c] != "textblock" and not view._is_abstract(c)]
    present = set(allf["concept"].unique())
    cands = [c for c in cands if c in present]
    concept = c2.selectbox("Disclosure", cands, format_func=lambda c: view.clean(label(c)), key="cmp_c")
    sub = allf[allf["concept"] == concept]
    dims = sorted(sub["dims"].unique(), key=lambda d: (d != "", d))
    c3, c4 = st.columns([3, 1])
    d = c3.selectbox("Breakdown", dims, format_func=lambda d: dims_label(d) or "(none)", key="cmp_d") if len(dims) > 1 else dims[0]
    periods = sorted(sub["period"].unique(), key=lambda p: view.PERIOD_ORDER.get(p, 9))
    p = c4.selectbox("Year", periods, format_func=lambda p: view.fy_label(fy, p), key="cmp_p")
    sel = sub[(sub["dims"] == d) & (sub["period"] == p)].drop_duplicates("symbol")
    out = fl[["rank", "symbol", "company"]].merge(sel[["symbol", "value", "unit"]], on="symbol", how="inner")
    num = pd.to_numeric(out["value"], errors="coerce")
    if num.notna().mean() > 0.8:
        out["value"] = num
    st.write(f"{len(out)} companies reported this value.")
    st.dataframe(out.sort_values("rank"), hide_index=True, use_container_width=True)

if page == "dl":
    st.caption("Download values for many companies at once. Values are raw XBRL (percentages as fractions, amounts as filed).")
    c1, c2 = st.columns(2)
    d_fys = c1.multiselect("Financial years", fys(), default=[fy])
    d_groups = c2.multiselect("Sections", list(GROUP_TITLES), default=list(GROUP_TITLES), format_func=lambda k: GROUP_TITLES[k])
    scope = st.radio("Companies", ["All companies", "Choose companies"], horizontal=True)
    syms = None
    if scope == "Choose companies":
        syms = tuple(st.multiselect("Companies", ok["symbol"].tolist(), default=[pick]))
    shape = st.radio("Layout", ["Long: one row per value", "Wide: one row per company, one column per value"], horizontal=False)
    fmt_ = st.radio("File", ["CSV", "Excel"], horizontal=True)
    if st.button("Prepare file", type="primary") and d_fys and d_groups:
        with st.spinner("Building..."):
            df = pd.concat([labelled(y, syms, tuple(d_groups)) for y in d_fys], ignore_index=True)
            if shape.startswith("Wide"):
                df["column"] = df["section"] + " | " + df["disclosure"] + \
                    df["breakdown"].where(df["breakdown"] == "", " | " + df["breakdown"]) + " | " + df["period"]
                df = df.pivot_table(index=["fy", "rank", "symbol", "company"], columns="column", values="value",
                                    aggfunc="first").reset_index()
            st.write(f"{len(df):,} rows × {df.shape[1]:,} columns")
            name = f"BRSR_{'_'.join(d_fys)}_{len(d_groups)}sections"
            if fmt_ == "Excel":
                if len(df) > 1_000_000 or df.shape[1] > 16_000:
                    st.error("Too large for Excel; choose CSV or fewer sections/companies.")
                else:
                    buf = io.BytesIO()
                    df.to_excel(buf, index=False)
                    st.download_button("Download Excel", buf.getvalue(), name + ".xlsx")
            else:
                st.download_button("Download CSV", df.to_csv(index=False).encode(), name + ".csv", "text/csv")
