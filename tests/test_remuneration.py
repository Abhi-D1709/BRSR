import os

from brsr import pdf as pdfx, xbrl
from brsr.compare import reconcile
from brsr.sections import remuneration as sec
from brsr.units import parse_number
from run import keys_for
from tests.fixtures import make_pdf, make_xbrl


def test_parse_number():
    assert parse_number("12,34,567")[0] == 1234567
    assert parse_number("₹ 1.25 Cr")[0] == 12500000
    assert parse_number("45.6 lakh")[0] == 4560000
    assert parse_number("12.5", 1e5)[0] == 1250000
    assert parse_number("Nil")[0] == 0


def test_end_to_end(tmp_path):
    x, p = os.path.join(tmp_path, "f.xml"), os.path.join(tmp_path, "f.pdf")
    make_xbrl(x)
    make_pdf(p)
    rows = reconcile(sec.extract_xbrl(xbrl.parse(x)), pdfx.extract_rows(p, sec), keys_for(sec))
    by = {(r["row"], r["gender"], r["measure"]): r for r in rows}

    assert by[("BoD", "Male", "Median")]["status"] == "MATCH"
    assert by[("Employees", "Female", "Number")]["status"] == "MATCH"
    kmp = by[("KMP", "Male", "Median")]
    assert kmp["status"] == "SCALE_ERROR" and "lakh" in kmp["note"]
    assert kmp["final_value"] == 25000000          # PDF wins
    w = by[("Workers", "Female", "Median")]
    assert w["status"] == "MISMATCH" and w["final_value"] == 300000
    fw = by[sec.FEMALE_WAGES_KEY]
    assert fw["pdf_value"] == 22.15
    # XBRL stores 0.2215 (fraction) vs PDF 22.15 (%) -> same number, not an error
    assert fw["status"] == "MATCH" and fw["final_value"] == 22.15
