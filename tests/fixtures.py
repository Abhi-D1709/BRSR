"""Synthetic XBRL + PDF pair using real NSE BRSR tag names, with deliberate XBRL errors."""
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table

REM = [  # label, number concept, median concept, male n, male median ₹, female n, female median ₹
    ("Board of Directors (BoD)", "NumberOfBoardOfDirectorsForRemunerationOrSalaryOrWages",
     "MedianOfRemunerationOrSalaryOrWagesOfBoardOfDirectors", 8, 4500000, 3, 4200000),
    ("Key Managerial Personnel", "NumberOfKeyManagerialPersonnelForRemunerationOrSalaryOrWages",
     "MedianOfRemunerationOrSalaryOrWagesOfKeyManagerialPersonnel", 3, 25000000, 1, 18000000),
    ("Employees other than BoD and KMP", "NumberOfEmployeesOtherThanBodAndKMPForRemunerationOrSalaryOrWages",
     "MedianOfRemunerationOrSalaryOrWagesOfEmployeesOtherThanBodAndKMP", 1200, 850000, 400, 790000),
    ("Workers", "NumberOfWorkersForRemunerationOrSalaryOrWages",
     "MedianOfRemunerationOrSalaryOrWagesOfWorkers", 300, 320000, 50, 300000),
]
XBRL_OVERRIDE = {  # (median concept, gender) -> wrong XBRL value
    ("MedianOfRemunerationOrSalaryOrWagesOfKeyManagerialPersonnel", "Male"): 250,   # lakh entered as ₹
    ("MedianOfRemunerationOrSalaryOrWagesOfWorkers", "Female"): 310000,             # typo
}
ENERGY = [  # label, concept, current GJ, previous GJ
    ("Total electricity consumption (A)", "TotalElectricityConsumptionFromRenewableSources", 636639, 582411),
    ("Total fuel consumption (B)", "TotalFuelConsumptionFromRenewableSources", 3472, 3291),
    ("Total energy consumed (A+B+C+D+E+F)", "TotalEnergyConsumedFromRenewableAndNonRenewableSources", 887193, 850434),
]


def make_xbrl(path):
    ctx = []
    facts = []
    for pid, (s, e) in {"CY": ("2025-04-01", "2026-03-31"), "PY": ("2024-04-01", "2025-03-31")}.items():
        ctx.append(f'<xbrli:context id="{pid}"><xbrli:entity><xbrli:identifier scheme="x">X</xbrli:identifier>'
                   f'</xbrli:entity><xbrli:period><xbrli:startDate>{s}</xbrli:startDate><xbrli:endDate>{e}'
                   f'</xbrli:endDate></xbrli:period></xbrli:context>')
    for g in ("Male", "Female"):
        ctx.append(f'<xbrli:context id="CY_{g}"><xbrli:entity><xbrli:identifier scheme="x">X</xbrli:identifier>'
                   f'<xbrli:segment><xbrldi:explicitMember dimension="in-capmkt:GenderAxis">in-capmkt:{g}Member'
                   f'</xbrldi:explicitMember></xbrli:segment></xbrli:entity><xbrli:period><xbrli:startDate>2025-04-01'
                   f'</xbrli:startDate><xbrli:endDate>2026-03-31</xbrli:endDate></xbrli:period></xbrli:context>')
    for _, nc, mc, mn, mm, fn, fm in REM:
        for g, n, med in (("Male", mn, mm), ("Female", fn, fm)):
            med = XBRL_OVERRIDE.get((mc, g), med)
            facts.append(f'<in-capmkt:{nc} contextRef="CY_{g}" unitRef="pure" decimals="0">{n}</in-capmkt:{nc}>')
            facts.append(f'<in-capmkt:{mc} contextRef="CY_{g}" unitRef="INR" decimals="0">{med}</in-capmkt:{mc}>')
    c = "PercentageOfGrossWagesPaidToFemaleToTotalWagesPaid"
    facts += [f'<in-capmkt:{c} contextRef="CY" unitRef="pure" decimals="INF">0.2215</in-capmkt:{c}>',
              f'<in-capmkt:{c} contextRef="PY" unitRef="pure" decimals="INF">0.201</in-capmkt:{c}>']
    for _, c, cy, py in ENERGY:
        cy = cy * 1000 if c == "TotalFuelConsumptionFromRenewableSources" else cy   # MJ figure tagged GJ
        facts += [f'<in-capmkt:{c} contextRef="CY" unitRef="GJ" decimals="INF">{cy}</in-capmkt:{c}>',
                  f'<in-capmkt:{c} contextRef="PY" unitRef="GJ" decimals="INF">{py}</in-capmkt:{c}>']
    open(path, "w").write(f'''<?xml version="1.0" encoding="UTF-8"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
 xmlns:in-capmkt="https://www.sebi.gov.in/xbrl/brsr">
<xbrli:unit id="INR"><xbrli:measure>iso4217:INR</xbrli:measure></xbrli:unit>
<xbrli:unit id="pure"><xbrli:measure>xbrli:pure</xbrli:measure></xbrli:unit>
<xbrli:unit id="GJ"><xbrli:measure>in-capmkt:GJ</xbrli:measure></xbrli:unit>
{"".join(ctx)}
{"".join(facts)}
</xbrli:xbrl>''')


def make_pdf(path):
    st = getSampleStyleSheet()
    P = lambda t: Paragraph(t, st["BodyText"])
    rem = [["", "Male", "", "Female", ""],
           ["", "Number", "Median remuneration (₹ in lakh)", "Number", "Median remuneration (₹ in lakh)"]]
    rem += [[label, str(mn), f"{mm / 1e5:.2f}", str(fn), f"{fm / 1e5:.2f}"] for label, _, _, mn, mm, fn, fm in REM]
    en = [["Parameter", "FY 2025-26 (in GJ)", "FY 2024-25 (in GJ)"]]
    en += [[label, f"{cy:,}", f"{py:,}"] for label, _, cy, py in ENERGY]
    story = [P("3. (a) Details of remuneration/salary/wages"), Table(rem),
             P("(b) Gross wages paid to females as % of total wages paid by the entity"),
             Table([["", "FY 2025-26", "FY 2024-25"], ["Gross wages paid to females as % of total wages", "22.15", "20.10"]]),
             P("4. Do you have a focal point responsible for addressing human rights?"),
             P("1. Details of total energy consumption (in Joules or multiples) and energy intensity"), Table(en)]
    SimpleDocTemplate(path, pagesize=A4).build(story)
