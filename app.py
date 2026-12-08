"""BRSR XBRL vs PDF verification dashboard.   Run:  streamlit run app.py"""
import math
import os

import pandas as pd
import streamlit as st

DATA = os.path.join(os.path.dirname(__file__), "results")

st.set_page_config(page_title="BRSR Data Verification", page_icon="📊", layout="wide")

# ----------------------------------------------------------------------------- labels
SECTIONS = {
    "workforce": "Employees & workers (Q20)",
    "remuneration": "Remuneration / Salary / Wages",
    "energy": "Energy consumption & intensity",
    "water": "Water withdrawal & consumption",
    "ghg": "GHG emissions (Scope 1 & 2)",
    "hrtraining": "Human rights training (P5 Q1)",
}
ROWS = {
    "workforce": {f"{p}_{k}": f"{t} – {lab}" for p, t in (("Emp", "Employees"), ("Wrk", "Workers"),
                                                        ("DAEmp", "Differently abled employees"),
                                                        ("DAWrk", "Differently abled workers"))
                  for k, lab in (("Permanent", "Permanent"), ("OtherThanPermanent", "Other than permanent"),
                                 ("Total", "Total"))},
    "remuneration": {"BoD": "Board of Directors (BoD)", "KMP": "Key Managerial Personnel (KMP)",
                     "Employees": "Employees other than BoD and KMP", "Workers": "Workers",
                     "FemaleWagesPct": "Gross wages paid to females (% of total)"},
    "energy": {"RE_Electricity": "Renewable – electricity (A)", "RE_Fuel": "Renewable – fuel (B)",
               "RE_Other": "Renewable – other sources (C)", "RE_Total": "Total renewable (A+B+C)",
               "NRE_Electricity": "Non-renewable – electricity (D)", "NRE_Fuel": "Non-renewable – fuel (E)",
               "NRE_Other": "Non-renewable – other sources (F)", "NRE_Total": "Total non-renewable (D+E+F)",
               "Total": "Total energy consumed", "IntensityPerRupee": "Intensity per ₹ of turnover",
               "IntensityPPP": "Intensity per ₹ of turnover (PPP)", "IntensityPhysical": "Intensity – physical output"},
    "water": {"SurfaceWater": "Surface water", "Groundwater": "Groundwater", "ThirdParty": "Third-party water",
              "Seawater": "Seawater / desalinated", "Others": "Others", "TotalWithdrawal": "Total withdrawal",
              "TotalConsumption": "Total consumption", "IntensityPerRupee": "Intensity per ₹ of turnover",
              "IntensityPPP": "Intensity per ₹ of turnover (PPP)", "IntensityPhysical": "Intensity – physical output"},
    "ghg": {"Scope1": "Total Scope 1 emissions", "Scope2": "Total Scope 2 emissions",
            "IntensityPerRupee": "Scope 1+2 intensity per ₹ of turnover",
            "IntensityPPP": "Scope 1+2 intensity per ₹ (PPP)", "IntensityPhysical": "Scope 1+2 intensity – physical output"},
}
ROWS["hrtraining"] = {f"{p}_{k}": f"{t} – {lab}" for p, t in (("Emp", "Employees"), ("Wrk", "Workers"))
                      for k, lab in (("Permanent", "Permanent"), ("OtherThanPermanent", "Other than permanent"),
                                     ("Total", "Total"))}
UNITS = {"energy": "GJ", "water": "kL", "ghg": "tCO₂e"}

STATUS = {  # label, colour, meaning
    "MATCH": ("Verified", "#1b7f3b", "XBRL agrees with the PDF"),
    "NOT_REPORTED": ("Not reported", "#6b7280", "Blank / NA in both"),
    "BASIS_DIFF": ("Basis differs", "#2563eb", "PPP intensity on a different denominator; XBRL kept"),
    "MISMATCH": ("Mismatch", "#c62828", "XBRL differs from the PDF; PDF value used"),
    "SCALE_ERROR": ("Scale error", "#d9480f", "XBRL off by 10ⁿ (e.g. lakh/crore); PDF value used"),
    "UNIT_MISMATCH": ("Unit error", "#d9480f", "Same number, wrong unit tagged in XBRL; PDF value used"),
    "MISTAGGED": ("Mis-tagged", "#7c3aed", "XBRL value belongs to another row; PDF value used"),
    "PDF_NOT_FOUND": ("Needs review", "#b7791f", "Could not read the PDF row; XBRL value used"),
    "PDF_UNCONFIRMED": ("PDF differs – unconfirmed", "#a16207", "A PDF reading differs from XBRL but no second independent reader confirms it; XBRL kept"),
    "XBRL_INCONSISTENT": ("XBRL doesn't add up", "#b45309", "PDF row unreadable and XBRL totals inconsistent; XBRL value used, review"),
    "XBRL_MISSING": ("XBRL missing", "#6b7280", "Not tagged in XBRL; PDF value used"),
    "Q20_FILLED": ("Filled from Q20", "#0e7490", "PDF shows 0 / – for this headcount; value added from the Q20 table (not from the PDF)"),
}
OK = ("MATCH", "NOT_REPORTED", "BASIS_DIFF")
ERRORS = ("MISMATCH", "SCALE_ERROR", "UNIT_MISMATCH", "MISTAGGED")

st.markdown("""
<style>
  .block-container {padding-top: 1.6rem;}
  .badge {display:inline-block;padding:2px 9px;border-radius:10px;color:#fff;font-size:0.78rem;font-weight:600}
  .kpi {border:1px solid #e5e7eb;border-radius:10px;padding:14px 18px;background:#fafafa}
  .kpi .v {font-size:1.7rem;font-weight:700;color:#111827}
  .kpi .l {font-size:0.82rem;color:#6b7280;text-transform:uppercase;letter-spacing:.04em}
  table.brsr {border-collapse:collapse;width:100%;font-size:0.92rem}
  table.brsr th {background:#f3f4f6;text-align:left;padding:8px;border:1px solid #e5e7eb;font-weight:600}
  table.brsr td {padding:8px;border:1px solid #e5e7eb;vertical-align:top}
  table.brsr td.num {text-align:right;font-variant-numeric:tabular-nums}
  .sub {color:#6b7280;font-size:0.75rem}
</style>""", unsafe_allow_html=True)


# ----------------------------------------------------------------------------- data
@st.cache_data
def load():
    vp = os.path.join(DATA, "values.csv.gz")
    v = pd.read_csv(vp if os.path.exists(vp) else os.path.join(DATA, "values.csv"),
                    dtype={"xbrl_raw": str, "pdf_raw": str, "fy": str})
    s = pd.read_csv(os.path.join(DATA, "summary.csv"), dtype={"fy": str})
    for d in (v, s):
        if "fy" not in d:
            d["fy"] = "2025-26"
        d["fy"] = d["fy"].fillna("2025-26")
    v["note"] = v["note"].fillna("")
    for c in ("check", "review"):
        v[c] = v[c].fillna("") if c in v else ""
    return v, s


@st.cache_data
def crosscheck():
    p = os.path.join(DATA, "hrtraining_vs_q20.csv")
    return pd.read_csv(p, dtype={"fy": str, "q20_fy": str}) if os.path.exists(p) else pd.DataFrame(
        columns=["fy", "symbol", "row", "period", "q20_fy", "training_total", "training_status", "q20_total",
                 "q20_status", "difference", "result"])


def indian(n: float, dec: int = 0) -> str:
    """12345678.9 -> 1,23,45,679 (Indian digit grouping)."""
    neg, n = n < 0, abs(n)
    whole, frac = f"{n:.{dec}f}".split(".") if dec else (f"{n:.0f}", "")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join(([head] if head else []) + parts + [tail])
    return ("-" if neg else "") + whole + ("." + frac if frac else "")


def fmt(val, section: str, row: str, col: str) -> str:
    if val is None or (isinstance(val, float) and math.isnan(val)):
        return "—"
    val = float(val)
    if row == "FemaleWagesPct":
        return f"{val * 100:.2f}%" if abs(val) <= 1 else f"{val:.2f}%"
    if section in ("workforce", "hrtraining"):
        if col.endswith("Pct"):
            return f"{val:.0f}%" if val == int(val) else f"{val:.2f}%"
        return indian(val)
    if section == "remuneration":
        return indian(val) if col.endswith("Number") else "₹ " + indian(val)
    if "Intensity" in row:
        return f"{val:.4g}" if abs(val) >= 1e-3 or val == 0 else f"{val:.3e}"
    return indian(val, 2 if abs(val) < 100 and val != int(val) else 0)


def badge(status: str) -> str:
    lab, col, tip = STATUS.get(status, (status, "#6b7280", ""))
    return f'<span class="badge" style="background:{col}" title="{tip}">{lab}</span>'


def kpi(col, label, value):
    col.markdown(f'<div class="kpi"><div class="l">{label}</div><div class="v">{value}</div></div>',
                 unsafe_allow_html=True)


def _num(x) -> str:
    try:
        return f"{float(x):,.6g}"
    except (TypeError, ValueError):
        return "—"


def verdict(r) -> tuple[str, str]:
    """(verdict, what the error is) for one value row."""
    st_, note = r["status"], r.get("note") or ""
    chk = r.get("check") if isinstance(r.get("check"), str) else ""
    x, p = _num(r["xbrl_value"]), (r["pdf_raw"] if isinstance(r["pdf_raw"], str) else _num(r["pdf_value"]))
    if st_ in ("MATCH", "BASIS_DIFF", "NOT_REPORTED"):
        v, e = "Correct", ""
        if "likely PDF misread" in note:
            e = "XBRL kept: the PDF reading did not add up (low confidence)"
        elif st_ == "BASIS_DIFF":
            e = "PPP intensity on a different basis in the PDF; XBRL kept"
    elif st_ == "MISMATCH":
        v, e = "Wrong in XBRL – corrected from PDF", f"XBRL {x} differs from PDF {p}"
    elif st_ == "SCALE_ERROR":
        v, e = "Wrong in XBRL – corrected from PDF", f"XBRL {x} off by a power of 10 vs PDF {p} (lakh/crore/thousand)"
    elif st_ == "UNIT_MISMATCH":
        v, e = "Wrong in XBRL – corrected from PDF", f"XBRL has the PDF number ({x}) but tagged in the wrong unit"
    elif st_ == "MISTAGGED":
        v, e = "Wrong in XBRL – corrected from PDF", f"XBRL {x} belongs to another row (tag shifted); PDF {p}"
    elif st_ == "Q20_FILLED":
        v, e = "Added from Q20 (not in PDF)", note.split("; ")[-1] if note else "value added from the Q20 headcount"
    elif st_ == "XBRL_MISSING":
        v, e = "Wrong in XBRL – corrected from PDF", f"not tagged in XBRL; PDF value {p} used"
    elif st_ == "PDF_UNCONFIRMED":
        v, e = "Not verified", "a PDF reading differs from XBRL but no second reader confirms it; XBRL kept"
    elif st_ == "XBRL_INCONSISTENT":
        v, e = "Not verified", "PDF row unreadable and the XBRL figures don't add up"
    else:  # PDF_NOT_FOUND
        v = "Not verified"
        e = ("scanned PDF" if "scanned" in note else "PDF cross-refers elsewhere" if "cross-refers" in note
             else "PDF row could not be read") + "; XBRL value used unchecked"
    if chk:
        v = "Doesn't add up" + ("" if v == "Correct" else f" (also: {v.lower()})")
        e = (e + "; " if e else "") + "doesn't add up – " + chk
    rev = r.get("review") or ""
    if rev:
        e = (e + "; " if e else "") + "review – " + rev
    return v, e


values, summary = load()
FYS = sorted(values["fy"].unique(), reverse=True)
st.sidebar.title("BRSR Verification")
fy = st.sidebar.selectbox("Financial year", FYS)
values, summary = values[values["fy"] == fy], summary[summary["fy"] == fy]
ok_cos = summary[summary["result"] == "ok"]

# ----------------------------------------------------------------------------- sidebar
st.sidebar.caption("XBRL filings checked against the PDF report (the source of truth). "
                   "Where they differ, the PDF value is used.")
page = st.sidebar.radio("View", ["Overview", "Company report", "Discrepancies", "HR training vs Q20", "Download data"])
st.sidebar.divider()
st.sidebar.markdown("**Status legend**")
st.sidebar.markdown("".join(f'<div style="margin:4px 0">{badge(k)}<div class="sub" style="margin:1px 0 6px 2px">{tip}</div></div>'
                             for k, (lab, col, tip) in STATUS.items()), unsafe_allow_html=True)
st.sidebar.divider()
st.sidebar.caption(f"Source: NSE BRSR filings, FY {fy}")


def company_table() -> pd.DataFrame:
    rows = []
    for _, r in ok_cos.iterrows():
        sub = values[values["symbol"] == r["symbol"]]
        n = len(sub)
        rows.append({
            "Company": r["symbol"],
            "Values": n,
            "Verified %": round(100 * sub["status"].isin(OK).mean(), 1) if n else 0,
            "XBRL errors": int(sub["status"].isin(ERRORS).sum()),
            "Needs review": int(sub["status"].isin(["PDF_NOT_FOUND", "PDF_UNCONFIRMED", "XBRL_INCONSISTENT"]).sum()),
        })
    return pd.DataFrame(rows).sort_values("Verified %", ascending=False)


# ----------------------------------------------------------------------------- pages
if page == "Overview":
    st.title("BRSR data verification — overview")
    st.caption("Each value in the company's XBRL filing is located in the PDF report and compared.")
    c1, c2, c3, c4, c5 = st.columns(5)
    kpi(c1, "Companies verified", f"{len(ok_cos)} / {len(summary)}")
    kpi(c2, "Values checked", indian(len(values)))
    kpi(c3, "Agree with PDF", f"{100 * values['status'].isin(OK).mean():.1f}%")
    kpi(c4, "XBRL errors corrected", indian(int(values["status"].isin(ERRORS).sum())))
    kpi(c5, "Need manual review", indian(int(values["status"].isin(["PDF_NOT_FOUND", "PDF_UNCONFIRMED", "XBRL_INCONSISTENT"]).sum())))
    st.write("")

    left, right = st.columns([3, 2])
    with left:
        st.subheader("Companies")
        ct = company_table()
        st.dataframe(ct, hide_index=True, width="stretch", height=460,
                     column_config={"Verified %": st.column_config.ProgressColumn(
                         "Verified %", min_value=0, max_value=100, format="%.1f%%")})
    with right:
        st.subheader("Results by status")
        sc = values["status"].value_counts().rename_axis("status").reset_index(name="values")
        sc["Status"] = sc["status"].map(lambda s: STATUS.get(s, (s,))[0])
        st.bar_chart(sc.set_index("Status")["values"], horizontal=True, color="#374151", height=260)
        st.subheader("XBRL errors by section")
        es = values[values["status"].isin(ERRORS)]["section"].map(SECTIONS).value_counts()
        st.bar_chart(es, horizontal=True, color="#c62828", height=180)

    skipped = summary[summary["result"] != "ok"]
    if len(skipped):
        with st.expander(f"Not verified ({len(skipped)} companies)"):
            def reason(s):
                s = str(s)
                return ("PDF not available on NSE (404)" if "404" in s else "PDF on NSE is truncated" if "truncated" in s
                        else "No BRSR filing listed on NSE" if "no BRSR" in s else s[:80])
            st.dataframe(pd.DataFrame({"Company": skipped["symbol"], "Reason": skipped["result"].map(reason)}),
                         hide_index=True, width="stretch")

elif page == "Company report":
    cos = sorted(ok_cos["symbol"])
    sym = st.selectbox("Company", cos, index=cos.index("INFY") if "INFY" in cos else 0)
    sub = values[values["symbol"] == sym]
    st.title(sym)
    c1, c2, c3, c4 = st.columns(4)
    kpi(c1, "Values", len(sub))
    kpi(c2, "Verified", f"{100 * sub['status'].isin(OK).mean():.0f}%")
    kpi(c3, "XBRL errors corrected", int(sub["status"].isin(ERRORS).sum()))
    kpi(c4, "Needs review", int(sub["status"].isin(["PDF_NOT_FOUND", "PDF_UNCONFIRMED", "XBRL_INCONSISTENT"]).sum()))
    st.write("")
    only_flags = st.toggle("Show only flagged values", value=False)

    tabs = st.tabs([SECTIONS[s] for s in SECTIONS])
    for tab, sec in zip(tabs, SECTIONS):
        with tab:
            d = sub[sub["section"] == sec]
            if d.empty:
                st.info("No data.")
                continue
            if sec == "workforce":
                st.markdown("**Details as at the end of the financial year** — final values (PDF wins on conflict)")
                cols = ["Total", "Male/Number", "Male/Pct", "Female/Number", "Female/Pct"]
                for pre, title in (("Emp", "a. Employees (including differently abled)"),
                                   ("Wrk", "b. Workers (including differently abled)"),
                                   ("DAEmp", "c. Differently abled employees"), ("DAWrk", "d. Differently abled workers")):
                    html = (f'<b>{title}</b><table class="brsr"><tr><th rowspan=2>Particulars</th><th rowspan=2>Total (A)</th>'
                            '<th colspan=2>Male</th><th colspan=2>Female</th></tr>'
                            '<tr><th>No. (B)</th><th>% (B/A)</th><th>No. (C)</th><th>% (C/A)</th></tr>')
                    for k in ("Permanent", "OtherThanPermanent", "Total"):
                        rk = f"{pre}_{k}"
                        rr = d[d["row"] == rk].set_index("col")
                        if rr.empty or (only_flags and rr["status"].isin(OK).all()):
                            continue
                        html += f"<tr><td>{ROWS[sec][rk].split(' – ')[1]}</td>"
                        for c in cols:
                            if c in rr.index:
                                x = rr.loc[c]
                                extra = ""
                                if x["status"] not in OK:
                                    extra = f'<br><span class="sub">XBRL: {fmt(x["xbrl_value"], sec, rk, c)}</span>'
                                html += f'<td class="num">{fmt(x["final_value"], sec, rk, c)}<br>{badge(x["status"])}{extra}</td>'
                            else:
                                html += "<td>—</td>"
                        html += "</tr>"
                    st.markdown(html + "</table><br>", unsafe_allow_html=True)
            elif sec == "hrtraining":
                st.markdown("**Employees and workers provided training on human rights issues and policies** — "
                            "final values (PDF wins on conflict)")
                cols = ["CY/Total", "CY/Covered", "CY/Pct", "PY/Total", "PY/Covered", "PY/Pct"]
                html = ('<table class="brsr"><tr><th rowspan=2>Category</th><th colspan=3>Current FY</th>'
                        '<th colspan=3>Previous FY</th></tr><tr><th>Total (A)</th><th>Covered (B)</th><th>% (B/A)</th>'
                        '<th>Total (C)</th><th>Covered (D)</th><th>% (D/C)</th></tr>')
                for rk, lab in ROWS[sec].items():
                    rr = d[d["row"] == rk].set_index("col")
                    if rr.empty or (only_flags and rr["status"].isin(OK).all()):
                        continue
                    html += f"<tr><td>{lab}</td>"
                    for c in cols:
                        if c in rr.index:
                            x = rr.loc[c]
                            extra = ""
                            if x["status"] not in OK:
                                extra = f'<br><span class="sub">XBRL: {fmt(x["xbrl_value"], sec, rk, c)}</span>'
                            html += f'<td class="num">{fmt(x["final_value"], sec, rk, c)}<br>{badge(x["status"])}{extra}</td>'
                        else:
                            html += "<td>—</td>"
                    html += "</tr>"
                st.markdown(html + "</table>", unsafe_allow_html=True)
                cc = crosscheck()
                cc = cc[(cc["symbol"] == sym) & (cc["fy"] == fy)]
                if len(cc):
                    st.markdown("**Total column vs Employees & workers (Q20)**")
                    st.dataframe(cc.assign(row=cc["row"].map(ROWS[sec]))[
                        ["row", "period", "training_total", "q20_fy", "q20_total", "difference", "result"]].rename(columns={
                            "row": "Row", "period": "Period", "training_total": "Training table Total",
                            "q20_fy": "Q20 of FY", "q20_total": "Q20 Total", "difference": "Difference", "result": "Result"}),
                        hide_index=True, width="stretch")
            elif sec == "remuneration":
                st.markdown("**a. Median remuneration / wages** — final values (PDF wins on conflict)")
                cols = ["Male/Number", "Male/Median", "Female/Number", "Female/Median"]
                html = ('<table class="brsr"><tr><th rowspan=2>Category</th><th colspan=2>Male</th><th colspan=2>Female</th></tr>'
                        '<tr><th>Number</th><th>Median remuneration</th><th>Number</th><th>Median remuneration</th></tr>')
                for rk in ["BoD", "KMP", "Employees", "Workers"]:
                    rr = d[d["row"] == rk].set_index("col")
                    if only_flags and rr["status"].isin(OK).all():
                        continue
                    html += f"<tr><td>{ROWS[sec][rk]}</td>"
                    for c in cols:
                        if c in rr.index:
                            x = rr.loc[c]
                            extra = ""
                            if x["status"] not in OK:
                                extra = f'<br><span class="sub">XBRL: {fmt(x["xbrl_value"], sec, rk, c)}</span>'
                            html += f'<td class="num">{fmt(x["final_value"], sec, rk, c)}<br>{badge(x["status"])}{extra}</td>'
                        else:
                            html += "<td>—</td>"
                    html += "</tr>"
                html += "</table>"
                st.markdown(html, unsafe_allow_html=True)
                fw = d[d["row"] == "FemaleWagesPct"].set_index("col")
                if not fw.empty:
                    st.markdown("**b. Gross wages paid to females as % of total wages**")
                    html = '<table class="brsr"><tr><th></th><th>Current FY</th><th>Previous FY</th></tr><tr><td>Gross wages paid to females</td>'
                    for c in ["current", "previous"]:
                        if c in fw.index:
                            x = fw.loc[c]
                            html += f'<td class="num">{fmt(x["final_value"], sec, "FemaleWagesPct", c)}<br>{badge(x["status"])}</td>'
                    st.markdown(html + "</tr></table>", unsafe_allow_html=True)
            else:
                unit = UNITS[sec]
                st.markdown(f"Final values · quantities in **{unit}**, intensities per ₹ of turnover "
                            "(physical-output intensities in the company's own unit)")
                html = ('<table class="brsr"><tr><th>Parameter</th><th>Current FY</th><th>Previous FY</th></tr>')
                for rk, lab in ROWS[sec].items():
                    rr = d[d["row"] == rk].set_index("col")
                    if rr.empty or (only_flags and rr["status"].isin(OK).all()):
                        continue
                    html += f"<tr><td>{lab}</td>"
                    for c in ["current", "previous"]:
                        if c in rr.index:
                            x = rr.loc[c]
                            extra = ""
                            if x["status"] not in OK:
                                extra = f'<br><span class="sub">XBRL: {fmt(x["xbrl_value"], sec, rk, c)}</span>'
                            html += f'<td class="num">{fmt(x["final_value"], sec, rk, c)}<br>{badge(x["status"])}{extra}</td>'
                        else:
                            html += "<td>—</td>"
                    html += "</tr>"
                st.markdown(html + "</table>", unsafe_allow_html=True)

            flagged = d[~d["status"].isin(OK) | (d["check"] != "")]
            if len(flagged):
                with st.expander(f"Details of {len(flagged)} flagged value(s)"):
                    st.dataframe(flagged[["row", "col", "status", "xbrl_raw", "xbrl_unit", "pdf_raw", "pdf_page", "note", "check"]]
                                 .rename(columns={"row": "Row", "col": "Column", "status": "Status", "xbrl_raw": "XBRL (as filed)",
                                                  "xbrl_unit": "XBRL unit", "pdf_raw": "PDF (as printed)",
                                                  "pdf_page": "PDF page", "note": "Note", "check": "Arithmetic check"}),
                                 hide_index=True, width="stretch")

elif page == "Discrepancies":
    st.title("Discrepancies")
    st.caption("Every value where the XBRL filing does not agree with the PDF, or the PDF could not be read.")
    f1, f2, f3 = st.columns(3)
    stat = f1.multiselect("Status", [s for s in STATUS if s not in OK], default=list(ERRORS),
                          format_func=lambda s: STATUS[s][0])
    secs = f2.multiselect("Section", list(SECTIONS), default=list(SECTIONS), format_func=SECTIONS.get)
    cos = f3.multiselect("Company", sorted(values["symbol"].unique()))
    arith = f1.checkbox("Also show values failing the arithmetic checks (totals / %)", value=True)
    d = values[(values["status"].isin(stat) | (arith & (values["check"] != ""))) & values["section"].isin(secs)]
    if cos:
        d = d[d["symbol"].isin(cos)]
    st.markdown(f"**{len(d)}** values")
    view = pd.DataFrame({
        "Company": d["symbol"], "Section": d["section"].map(SECTIONS),
        "Parameter": [ROWS.get(s, {}).get(r, r) for s, r in zip(d["section"], d["row"])],
        "Column": d["col"], "Status": d["status"].map(lambda s: STATUS[s][0]),
        "XBRL (as filed)": d["xbrl_raw"], "XBRL unit": d["xbrl_unit"], "PDF (as printed)": d["pdf_raw"],
        "PDF page": d["pdf_page"], "Final value": d["final_value"], "Note": d["note"], "Arithmetic check": d["check"],
    })
    st.dataframe(view, hide_index=True, width="stretch", height=600)
    st.download_button("Download as CSV", view.to_csv(index=False).encode(), f"brsr_discrepancies_fy{fy}.csv", "text/csv")

elif page == "HR training vs Q20":
    st.title("Human rights training (P5 Q1) vs Employees & workers (Q20)")
    st.caption("The training table's Total (A) should equal Q20's headcount for the same row and year; Total (C) is "
               "compared with Q20 of the previous year's filing. Final values of both tables are compared. A difference "
               "can be genuine (different cut-off, scope, staff on long leave), so it is a review item, not a correction.")
    cc = crosscheck()
    cc = cc[cc["fy"] == fy]
    if cc.empty:
        st.info("No data for this year.")
    else:
        c1, c2, c3, c4 = st.columns(4)
        kpi(c1, "Comparisons", indian(len(cc)))
        kpi(c2, "Match", indian(int((cc["result"] == "Match").sum())))
        kpi(c3, "Differ", indian(int((cc["result"] == "Differs").sum())))
        kpi(c4, "Companies with a difference", indian(cc.loc[cc["result"] == "Differs", "symbol"].nunique()))
        st.write("")
        f1, f2, f3 = st.columns(3)
        res = f1.multiselect("Result", sorted(cc["result"].unique()), default=["Differs"])
        per = f2.multiselect("Period", ["Current FY", "Previous FY"], default=["Current FY", "Previous FY"])
        cos = f3.multiselect("Company", sorted(cc["symbol"].unique()))
        d = cc[cc["result"].isin(res) & cc["period"].isin(per)]
        if cos:
            d = d[d["symbol"].isin(cos)]
        view = d.assign(row=d["row"].map(ROWS["hrtraining"]))[
            ["symbol", "row", "period", "training_total", "training_status", "q20_fy", "q20_total", "q20_status",
             "difference", "result"]].rename(columns={
                "symbol": "Company", "row": "Row", "period": "Period", "training_total": "Training table Total",
                "training_status": "Training status", "q20_fy": "Q20 of FY", "q20_total": "Q20 Total",
                "q20_status": "Q20 status", "difference": "Difference", "result": "Result"})
        st.markdown(f"**{len(view)}** rows")
        st.dataframe(view, hide_index=True, width="stretch", height=600)
        st.download_button("Download as CSV", view.to_csv(index=False).encode(), f"hrtraining_vs_q20_fy{fy}.csv", "text/csv")

else:
    st.title("Download verified data")
    st.caption("verdict: Correct (XBRL agrees with the PDF) · Wrong in XBRL – corrected from PDF · Not verified "
               "(PDF unreadable, XBRL used) · Doesn't add up (final figures fail a total / % check, whatever their source); "
               "'error' says what is wrong, incl. 'review –' items that may be genuine (other gender, big change between years…). "
               "Final value = XBRL where it agrees with the PDF, otherwise the PDF value (in base units: "
               "₹, GJ, kL, tCO₂e; intensities per ₹; percentages 0–100). The sidebar FY selects the year; "
               "'all years' files hold every FY.")
    secs = st.multiselect("Sections", list(SECTIONS), default=list(SECTIONS), format_func=SECTIONS.get)
    d = values[values["section"].isin(secs)]
    vd = [verdict(r) for r in d.to_dict("records")]
    clean = pd.DataFrame({
        "symbol": d["symbol"], "section": d["section"], "parameter": [ROWS.get(s, {}).get(r, r) for s, r in zip(d["section"], d["row"])],
        "column": d["col"], "final_value": d["final_value"], "verdict": [v for v, _ in vd], "error": [e for _, e in vd],
        "status": d["status"], "source": d["status"].map(
            lambda s: "XBRL (verified)" if s in OK else "XBRL (unverified)" if s in ("PDF_NOT_FOUND", "PDF_UNCONFIRMED", "XBRL_INCONSISTENT") else "PDF"),
        "xbrl_value": d["xbrl_value"], "pdf_value": d["pdf_value"], "pdf_page": d["pdf_page"], "note": d["note"],
        "check": d["check"],
    })
    st.dataframe(clean.head(200), hide_index=True, width="stretch", height=420)
    c1, c2 = st.columns(2)
    clean.insert(0, "fy", fy)
    c1.download_button("Download verified data (CSV)", clean.to_csv(index=False).encode(), f"brsr_verified_fy{fy}.csv", "text/csv")
    if "workforce" in secs:
        allv = load()[0]
        w = allv[allv["section"] == "workforce"]
        wide = w.pivot_table(index=["symbol", "fy", "row"], columns="col", values="final_value", aggfunc="first").reset_index()
        rank = lambda v: 3 if v.startswith("Doesn't add up") else {"Correct": 0, "Not verified": 1}.get(v, 2)
        vw = w.assign(_v=[verdict(r) for r in w.to_dict("records")])
        agg = vw.groupby(["symbol", "fy", "row"])["_v"].apply(lambda s: pd.Series({
            "verdict": max((v for v, _ in s), key=rank),
            "error": " | ".join(dict.fromkeys(e for _, e in s if e))})).unstack().reset_index()
        wide = wide.merge(agg, on=["symbol", "fy", "row"], how="left")
        wide["row"] = wide["row"].map(ROWS["workforce"])
        wide = wide[["symbol", "fy", "row", "Total", "Male/Number", "Male/Pct", "Female/Number", "Female/Pct", "verdict", "error"]]
        c1.download_button("Download employees & workers table (wide, all years)", wide.to_csv(index=False).encode(),
                           "brsr_employees_workers_all_years.csv", "text/csv")
    if "remuneration" in secs:
        r = d[(d["section"] == "remuneration") & (d["row"] != "FemaleWagesPct")]
        wide = r.pivot_table(index=["symbol", "row"], columns="col", values="final_value", aggfunc="first").reset_index()
        c2.download_button("Download remuneration table (wide)", wide.to_csv(index=False).encode(),
                           "brsr_remuneration.csv", "text/csv")
