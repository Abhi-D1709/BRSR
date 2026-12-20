from brsr import pdf


def test_slice_standard_headings():
    txt = ["cover"] * 5 + ["SECTION A: GENERAL DISCLOSURES"] + ["x"] * 4 + ["PRINCIPLE 9: Businesses should", "leadership", "annex"]
    assert pdf.slice_texts(txt) == (6, 12, "ok")


def test_slice_singular_and_typo_headings():
    assert pdf.slice_texts(["a"] * 3 + ["Section A: General Disclosure"] + ["PRINCIPLE 9"])[0] == 4
    assert pdf.slice_texts(["a"] * 3 + ["SECTION A: GENERAL DISLOSURES"] + ["PRINCIPLE 9"])[0] == 4


def test_slice_cin_fallback_and_p9_shorthand():
    cin = "1 Corporate Identity Number (CIN) of the Listed Entity\n2 Name of the Listed Entity"
    txt = ["a"] * 130 + [cin] + ["b"] * 5 + ["Describe the mechanisms to receive and respond to consumer complaints"] + ["c"] * 5 + ["d"] * 150
    assert pdf.slice_texts(txt) == (131, 139, "ok")


def test_slice_none_for_long_pdf_without_brsr():
    assert pdf.slice_texts(["nothing"] * 200)[2] == "no_brsr_section"
    assert pdf.slice_texts(["nothing"] * 50)[2] == "no_brsr_section"
    assert pdf.slice_texts(["Business Responsibility Report PRINCIPLE 9"] * 50) == (1, 50, "ok")


def test_truncated_detection():
    head = b"%PDF-1.7\r22650 0 obj\r<</Linearized 1/L 1000/O 5>>"
    assert pdf.truncated(head + b"x" * 100)
    assert not pdf.truncated(head + b"x" * 1000)
    assert not pdf.truncated(b"%PDF-1.4 plain")
