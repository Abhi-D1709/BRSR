import os

import pytest

from brsr import engine, xbrl
from brsr.sections import SECTIONS
from brsr.units import parse_number, quantity_factor, per_denominator
from tests.fixtures import make_pdf, make_xbrl


def test_parse_number():
    assert parse_number("12,34,567")[0] == 1234567
    assert parse_number("₹ 1.25 Cr")[0] == 12500000
    assert parse_number("45.6 lakh")[0] == 4560000
    assert parse_number("12.5", 1e5)[0] == 1250000
    assert parse_number("Nil")[0] == 0 and parse_number("NA")[0] == 0


def test_units():
    assert quantity_factor("energy", "(All quantities in TJ except where specified)") == 1e3
    assert quantity_factor("water", "(in million kilolitres)") == 1e6
    assert quantity_factor("ghg", "kilo tonnes of CO2 equivalent") == 1e3
    assert per_denominator("(in Giga Joules/Crore INR)") == 1e7


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    d = tmp_path_factory.mktemp("f")
    x, p = os.path.join(d, "f.xml"), os.path.join(d, "f.pdf")
    make_xbrl(x)
    make_pdf(p)
    facts = xbrl.parse(x)
    out = {}
    for name in ("remuneration", "energy"):
        for r in engine.run_section(SECTIONS[name], facts, p):
            out[(name, r["row"], r["col"])] = r
    return out


def test_remuneration(results):
    r = results
    assert r[("remuneration", "BoD", "Male/Median")]["status"] == "MATCH"
    assert r[("remuneration", "Employees", "Female/Number")]["status"] == "MATCH"
    kmp = r[("remuneration", "KMP", "Male/Median")]
    assert kmp["status"] in ("SCALE_ERROR", "UNIT_MISMATCH") and kmp["final_value"] == 25000000   # PDF wins
    w = r[("remuneration", "Workers", "Female/Median")]
    assert w["status"] == "MISMATCH" and w["final_value"] == 300000
    fw = r[("remuneration", "FemaleWagesPct", "current")]
    assert fw["status"] == "MATCH" and fw["final_value"] == pytest.approx(22.15)   # XBRL fraction -> %


def test_energy(results):
    r = results
    assert r[("energy", "RE_Electricity", "current")]["status"] == "MATCH"
    assert r[("energy", "Total", "previous")]["status"] == "MATCH"
    fuel = r[("energy", "RE_Fuel", "current")]
    assert fuel["status"] == "SCALE_ERROR" and fuel["final_value"] == 3472
    assert r[("energy", "RE_Other", "current")]["status"] == "NOT_REPORTED"
