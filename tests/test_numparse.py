import math

from brsr import numparse as n


def test_indian_grouping_and_footnote():
    assert n.parse_number("1,36,592")[0] == 136592
    assert n.parse_number("11,483 (3)")[0] == 11483
    assert n.parse_number("5*")[0] == 5
    assert [x.raw for x in n.numbers("11,483(3) 8,745")] == [11483, 8745]


def test_brackets_nil_and_units():
    assert n.parse_number("(1,234)")[0] == -1234
    for t in ("Nil", "-", "NA"):
        assert n.parse_number(t)[0] == 0
    assert n.parse_number("1.25 Cr")[0] == 1.25e7
    assert n.parse_number("45.6 lakh")[0] == 45.6e5
    assert n.parse_number("₹ 87,332")[0] == 87332


def test_decimals_and_header_scale():
    assert n.parse_number("22.20")[3] == 2
    assert n.detect_header_scale("Net worth (In ` crore) (1)") == 1e7
    assert n.detect_header_scale("(in INR Crore)") == 1e7
    assert n.detect_header_scale("Number of employees") == 1.0


def test_numbers_in_text_line():
    out = n.numbers("Turnover (in ₹): 2,67,021 crore, FY 2025-26 on page 12")
    assert len(out) == 1 and out[0].raw == 267021 and out[0].inline_scale == 1e7


def test_sig_digits():
    assert n.sig_digits(87332) == 5 and n.sig_digits(1200000) == 2 and math.isclose(n.sig_digits(0.00071), 2)
