import pandas as pd

from brsr import verify


def cells(rows):
    cols = ["symbol", "page", "source", "table", "row", "col", "text", "row_label", "col_header"]
    return pd.DataFrame([("X", *r) for r in rows], columns=cols)


def facts(*items):
    return pd.DataFrame([dict(symbol="X", concept=c, dims="", start="", end="", value=str(v), unit=u, decimals="0", period=p)
                         for c, v, u, p in items])


def run(fs, cs, status="ok"):
    return verify.verify_company("X", fs, cs, "2025-26", status).set_index(["concept", "period"])


def test_match_with_footnote_and_scale_error_and_unit_match():
    cs = cells([
        (5, "table", 0, 1, 1, "11,483 (3)", "Total Scope 1 emissions", "Fiscal 2026"),
        (5, "table", 1, 1, 1, "87,332", "(iii) Net worth (In ` crore)", ""),
        (6, "table", 2, 1, 1, "5,46,852", "Revenue from operations (in INR crore)", "FY 2025-26"),
    ])
    fs = facts(("TotalScope1Emissions", 11483, "tCO2e", "CY"),
               ("NetWorth", 87332, "INR", "CY"),
               ("RevenueFromOperations", 5468520000000, "INR", "CY"))
    r = run(fs, cs)
    assert r.loc[("TotalScope1Emissions", "CY"), "status"] == "MATCH"
    assert r.loc[("NetWorth", "CY"), "status"] == "SCALE_ERROR"
    rv = r.loc[("RevenueFromOperations", "CY")]
    assert rv.status == "MATCH" and "crore" in rv.note and rv.page == 6


def test_text_source_match():
    cs = cells([(6, "text", -1, 3, 0, "Turnover (in ₹): 2,67,021 crore", "", "")])
    r = run(facts(("Turnover", 2670210000000, "INR", "CY")), cs)
    assert r.iloc[0].status == "MATCH"


def test_not_found_ambiguous_no_pdf():
    cs = cells([(5, "table", 0, 1, 1, "4", "Number of x", "")])
    fs = facts(("TotalWasteGenerated", 123456, "t", "CY"), ("NumberOfEmployeesOrWorkersIncludingDifferentlyAbled", 4, "pure", "CY"))
    r = run(fs, cs)
    assert r.loc[("TotalWasteGenerated", "CY"), "status"] == "NOT_FOUND"
    assert r.loc[("NumberOfEmployeesOrWorkersIncludingDifferentlyAbled", "CY"), "status"] == "AMBIGUOUS"
    assert (run(fs, None, "scanned").status == "NO_PDF").all()


def test_percent_and_period_preference():
    cs = cells([(5, "table", 0, 1, 1, "22.2", "Females %", "FY 2025-26"),
                (5, "table", 0, 2, 1, "30.5", "Females %", "FY 2024-25")])
    fs = facts(("PercentageOfTrainedEmployeesOrWorkers", 0.222, "pure", "CY"), ("PercentageOfTrainedEmployeesOrWorkers", 0.305, "pure", "PY"))
    r = run(fs, cs)
    assert len(r) == 2 and (r.status == "MATCH").all()


def test_two_readers_duplicating_cells_do_not_trigger_equal_cells_rule():
    rows = []
    for reader in ("pymupdf", "docling"):
        for k, label in enumerate(["Item alpha", "Item beta", "Item gamma"]):
            rows.append(dict(symbol="X", page=5, source="table", table=0, row=k, col=1, text="2,50,000",
                             row_label=label, col_header="FY 2025-26", reader=reader))
    cs = pd.DataFrame(rows)
    assert len(cs) == 6
    r = run(facts(("PaidUpCapital", 250000, "INR", "CY")), cs)
    assert r.iloc[0].status == "MATCH"
    assert "equal cells" not in r.iloc[0].note


def test_facts_never_mutated():
    fs = facts(("NetWorth", 87332, "INR", "CY"))
    before = fs.copy()
    run(fs, cells([(5, "table", 0, 1, 1, "87,332", "Net worth (In crore)", "")]))
    pd.testing.assert_frame_equal(fs, before)
