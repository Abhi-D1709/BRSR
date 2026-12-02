"""Build a synthetic XBRL + PDF pair (PDF in ₹ lakh) with deliberate XBRL errors."""
from reportlab.lib.pagesizes import A4
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet

# (row label, category member, male n, male median ₹, female n, female median ₹)
DATA = [
    ("Board of Directors (BoD)", "BoardOfDirectorsMember", 8, 4500000, 3, 4200000),
    ("Key Managerial Personnel", "KeyManagerialPersonnelMember", 3, 25000000, 1, 18000000),
    ("Employees other than BoD and KMP", "EmployeesOtherThanBoardOfDirectorsAndKeyManagerialPersonnelMember",
     1200, 850000, 400, 790000),
    ("Workers", "WorkersMember", 300, 320000, 50, 300000),
]
ERRORS = {  # (category member, gender) -> XBRL value override for the median
    ("KeyManagerialPersonnelMember", "Male"): 250,             # entered in lakh, not ₹
    ("WorkersMember", "Female"): 310000,                       # plain typo
}


def make_xbrl(path):
    ctx, facts = [], []
    i = 0
    for _, cat, mn, mm, fn, fm in DATA:
        for g, n, med in (("Male", mn, mm), ("Female", fn, fm)):
            i += 1
            cid = f"D2025_{i}"
            ctx.append(f'''<xbrli:context id="{cid}"><xbrli:entity><xbrli:identifier scheme="x">X</xbrli:identifier>
<xbrli:segment><xbrldi:explicitMember dimension="in-capmkt:CategoryOfPersonsAxis">in-capmkt:{cat}</xbrldi:explicitMember>
<xbrldi:explicitMember dimension="in-capmkt:GenderAxis">in-capmkt:{g}Member</xbrldi:explicitMember></xbrli:segment></xbrli:entity>
<xbrli:period><xbrli:startDate>2024-04-01</xbrli:startDate><xbrli:endDate>2025-03-31</xbrli:endDate></xbrli:period></xbrli:context>''')
            med = ERRORS.get((cat, g), med)
            facts.append(f'<in-capmkt:NumberOfPersonsForRemuneration contextRef="{cid}" unitRef="pure" decimals="0">{n}</in-capmkt:NumberOfPersonsForRemuneration>')
            facts.append(f'<in-capmkt:MedianRemunerationSalaryWages contextRef="{cid}" unitRef="INR" decimals="INF">{med}</in-capmkt:MedianRemunerationSalaryWages>')
    ctx.append('''<xbrli:context id="D2025"><xbrli:entity><xbrli:identifier scheme="x">X</xbrli:identifier></xbrli:entity>
<xbrli:period><xbrli:startDate>2024-04-01</xbrli:startDate><xbrli:endDate>2025-03-31</xbrli:endDate></xbrli:period></xbrli:context>''')
    facts.append('<in-capmkt:GrossWagesPaidToFemalesAsPercentageOfTotalWages contextRef="D2025" unitRef="pure" decimals="4">0.2215</in-capmkt:GrossWagesPaidToFemalesAsPercentageOfTotalWages>')
    xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
 xmlns:iso4217="http://www.xbrl.org/2003/iso4217" xmlns:in-capmkt="https://www.sebi.gov.in/xbrl/brsr">
<xbrli:unit id="INR"><xbrli:measure>iso4217:INR</xbrli:measure></xbrli:unit>
<xbrli:unit id="pure"><xbrli:measure>xbrli:pure</xbrli:measure></xbrli:unit>
{''.join(ctx)}
{''.join(facts)}
</xbrli:xbrl>'''
    open(path, "w").write(xml)


def make_pdf(path):
    st = getSampleStyleSheet()
    rows = [["", "Male", "", "Female", ""],
            ["", "Number", "Median remuneration/ salary/ wages of respective category (₹ in lakh)",
             "Number", "Median remuneration/ salary/ wages of respective category (₹ in lakh)"]]
    for label, _, mn, mm, fn, fm in DATA:
        rows.append([label, str(mn), f"{mm/1e5:.2f}", str(fn), f"{fm/1e5:.2f}"])
    wrap = [[Paragraph(c, st["BodyText"]) for c in r] for r in rows]
    t = Table(wrap, colWidths=[150, 60, 110, 60, 110])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, "black")]))
    story = [Paragraph("PRINCIPLE 5 Businesses should respect and promote human rights", st["Heading2"]),
             Paragraph("3. (a) Details of remuneration/salary/wages (Amount in ₹ lakh)", st["BodyText"]),
             t,
             Paragraph("(b) Gross wages paid to females as % of total wages paid by the entity:", st["BodyText"]),
             Table([["", "FY 2024-25", "FY 2023-24"],
                    ["Gross wages paid to females as % of total wages", "22.15%", "20.10%"]],
                   style=[("GRID", (0, 0), (-1, -1), 0.5, "black")])]
    SimpleDocTemplate(path, pagesize=A4).build(story)
