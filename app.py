"""BRSR XBRL explorer — top 1,000 NSE companies by market cap.  streamlit run app.py"""
from __future__ import annotations

import os
import re

import pandas as pd
import streamlit as st

from brsr import export, view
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
.vb {font-size: 0.75rem; margin-left: 4px; cursor: help; font-weight: 700}
.vb-ok {color: #1a7f37} .vb-err {color: #d97706} .vb-nf {color: #8a94a3}
.brsr-wrap tr:nth-child(even) td {background: #fafbfc}
</style>""", unsafe_allow_html=True)


# ---------- data ----------
@st.cache_data
def fys() -> list[str]:
    return sorted((re.search(r"fy(\d{4}-\d{2})", f).group(1) for f in os.listdir(DATA) if f.startswith("facts_fy")), reverse=True)


@st.cache_data
def filings(fy: str) -> pd.DataFrame:
    return pd.read_csv(os.path.join(DATA, f"filings_fy{fy}.csv"))


@st.cache_data(max_entries=40)
def company_facts(fy: str, symbol: str) -> pd.DataFrame:
    return pd.read_parquet(os.path.join(DATA, f"facts_fy{fy}.parquet"), filters=[("symbol", "==", symbol)])


@st.cache_data(max_entries=40)
def company_verified(fy: str, symbol: str) -> pd.DataFrame:
    """PDF-check rows of one company (empty if not yet verified)."""
    p = os.path.join(DATA, f"verified_fy{fy}.parquet")
    if not os.path.exists(p):
        return pd.DataFrame()
    return pd.read_parquet(p, filters=[("symbol", "==", symbol)])


@st.cache_data(max_entries=200)
def company_blocks(fy: str, symbol: str, group: str, check: bool = True):
    f = company_facts(fy, symbol)
    bl, co = view.blocks(f, fy, group, company_verified(fy, symbol) if check else None)
    return bl, co.used


@st.cache_data
def concept_groups() -> dict:
    return view.concept_groups()


dims_label = export.dims_label


@st.cache_data(max_entries=20)
def concept_facts(fy: str, concept: str) -> pd.DataFrame:
    """One disclosure for all companies (reads only matching rows)."""
    return pd.read_parquet(os.path.join(DATA, f"facts_fy{fy}.parquet"), filters=[("concept", "==", concept)])


@st.cache_data
def concepts_present(fy: str) -> set:
    return set(pd.read_parquet(os.path.join(DATA, f"facts_fy{fy}.parquet"), columns=["concept"])["concept"].unique())


@st.cache_data(max_entries=20)
def company_csv(fy: str, symbol: str) -> bytes:
    return export.long_frame(fy, (symbol,)).to_csv(index=False).encode("utf-8-sig")


@st.cache_data
def verification_counts(fy: str) -> pd.DataFrame:
    """Status counts per company (reads only symbol+status columns)."""
    v = pd.read_parquet(os.path.join(DATA, f"verified_fy{fy}.parquet"), columns=["symbol", "status"])
    t = pd.crosstab(v["symbol"], v["status"])
    t.loc["ALL"] = t.sum()
    return t.sort_index()


# ---------- rendering ----------
def html_table(df: pd.DataFrame) -> str:
    html = df.to_html(index=False, na_rep="", escape=True, border=0)
    return '<div class="brsr-wrap">' + view.badges_html(html) + "</div>"


def render(fy: str, symbol: str, group: str, check: bool) -> None:
    bl, used = company_blocks(fy, symbol, group, check)
    if check and company_verified(fy, symbol).empty:
        st.caption("PDF check: not yet verified for this company.")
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
         "ver": "Verification", "cmp": "Compare companies", "dl": "Download data"}
st.sidebar.markdown("### BRSR XBRL explorer")
page = st.sidebar.radio("View", list(PAGES), format_func=lambda k: (" " if k.startswith("P") else "") + PAGES[k],
                        label_visibility="collapsed", index=1)
st.sidebar.caption("P1–P9 = Section C principles")
show_check = st.sidebar.checkbox("Show PDF check", value=True, help="✓ matches PDF · ⚠ scale error · ? not found in PDF")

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
           "(PDF check badges where available: see Verification); percentages shown ×100.")
if page in GROUP_TITLES:
    h1, h2 = st.columns([5, 1])
    h1.subheader(GROUP_TITLES[page] if page.startswith("P") else PAGES[page])
    h2.download_button(f"⬇ {pick} CSV", company_csv(fy, pick), f"BRSR_{pick}_FY{fy}.csv", "text/csv")
    render(fy, pick, page, show_check)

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

if page == "ver":
    vp = os.path.join(DATA, f"verified_fy{fy}.parquet")
    if not os.path.exists(vp):
        st.info(f"No verification results for FY {fy} yet.")
        st.stop()
    st.caption("XBRL values checked against the filing's PDF. MATCH = same value in PDF · SCALE_ERROR = PDF differs by a unit "
               "factor (crore/lakh/million) · NOT_FOUND = value not printed/located · AMBIGUOUS = several PDF candidates (not confirmed) · "
               "NO_PDF = PDF unavailable.")
    st.markdown("**Status counts**")
    st.dataframe(verification_counts(fy), use_container_width=True)
    v = company_verified(fy, pick)
    st.markdown(f"**{pick} · issues**")
    if v.empty:
        st.info("Not yet verified for this company.")
    else:
        sc = v["status"].value_counts()
        st.caption(" · ".join(f"{k} {n}" for k, n in sc.items()))
        sel = st.multiselect("Status", ["SCALE_ERROR", "NOT_FOUND"], default=["SCALE_ERROR", "NOT_FOUND"])
        t = v[v["status"].isin(sel)]
        q = st.text_input("Filter disclosure", "")
        pdf_base = row["pdf_url"]
        if "pdf_url" in v.columns and len(v) and isinstance(v["pdf_url"].iloc[0], str) and v["pdf_url"].iloc[0]:
            pdf_base = v["pdf_url"].iloc[0]  # annual-report fallback URL, when used
        out = pd.DataFrame({
            "Disclosure": t["concept"].map(lambda c: view.clean(label(c))),
            "Breakdown": t["dims"].map(dims_label), "Year": t["period"].map(lambda p: view.fy_label(fy, p)),
            "Status": t["status"], "XBRL value": t["xbrl_num"], "PDF value": t["pdf_value"], "Ratio": t["ratio"],
            "Page": t["page"], "PDF": [f"{pdf_base}#page={int(p)}" if pd.notna(p) else pdf_base for p in t["page"]]})
        if q:
            out = out[out["Disclosure"].str.contains(q, case=False, regex=False)]
        out = out.sort_values(["Status", "Disclosure"], ascending=[False, True])
        st.write(f"{len(out)} rows")
        st.dataframe(out, hide_index=True, use_container_width=True, column_config={
            "XBRL value": st.column_config.NumberColumn(format="%.6g"), "PDF value": st.column_config.NumberColumn(format="%.6g"),
            "Ratio": st.column_config.NumberColumn(format="%.3g"), "Page": st.column_config.NumberColumn(format="%d"),
            "PDF": st.column_config.LinkColumn("PDF", display_text="open")})

if page == "cmp":
    st.caption("One disclosure across all companies.")
    c1, c2 = st.columns([1, 3])
    g = c1.selectbox("Section", list(GROUP_TITLES), format_func=lambda k: GROUP_TITLES[k], key="cmp_g")
    cg = concept_groups()
    cands = [c for c in layout()["types"] if cg.get(c) == g and layout()["types"][c] != "textblock" and not view._is_abstract(c)]
    present = concepts_present(fy)
    cands = [c for c in cands if c in present]
    concept = c2.selectbox("Disclosure", cands, format_func=lambda c: view.clean(label(c)), key="cmp_c")
    sub = concept_facts(fy, concept)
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
    shape = st.radio("Layout", ["Long: one row per value", "Wide: one row per company, one column per value"])
    fmt_ = st.radio("File", ["CSV (zipped)", "Excel"], horizontal=True)
    st.caption("All companies × all sections is ~1.7M values per FY (~40 MB zipped): use zipped CSV. "
               f"Excel only for up to {export.EXCEL_MAX_ROWS:,} values. Wide layout gives one table per section.")
    if st.button("Prepare file", type="primary") and d_fys and d_groups:
        name = f"BRSR_FY{'_'.join(d_fys)}_" + ("all" if syms is None else f"{len(syms)}cos") + \
            ("_all-sections" if len(d_groups) == len(GROUP_TITLES) else "_" + "-".join(d_groups))
        wide = shape.startswith("Wide")
        with st.spinner("Building file..."):
            if fmt_ == "Excel":
                n = export.count(d_fys, syms, d_groups)
                if n > export.EXCEL_MAX_ROWS:
                    st.error(f"{n:,} values: too many for Excel. Choose zipped CSV, or fewer companies/sections.")
                else:
                    st.download_button("Download Excel", export.excel(d_fys, syms, d_groups, wide), name + ".xlsx")
            else:
                data = (export.wide_zip if wide else export.long_zip)(d_fys, syms, d_groups)
                st.write(f"Ready: {len(data) / 1e6:.1f} MB")
                st.download_button("Download zip", data, name + ".zip", "application/zip")
