"""Principle 5, Essential Indicator 3: Details of remuneration/salary/wages."""
from ..spec import Cell, Row, Section

G = "GenderAxis"


def _cells(num_concept, med_concept):
    out = []
    for g in ("Male", "Female"):
        d = ((G, f"{g}Member"),)
        out += [Cell(f"{g}/Number", num_concept, "count", dims=d), Cell(f"{g}/Median", med_concept, "money", dims=d)]
    return tuple(out)


SECTION = Section(
    name="remuneration",
    title="Details of Remuneration/Salary/Wages (P5 EI-3)",
    hint=r"details\s+of\s+remuneration\s*/\s*salary|median\s+remuneration|remuneration\s*/\s*salary\s*/\s*wages",
    unit_kind="money",
    end=r"focal\s+point|internal\s+mechanisms?\s+in\s+place\s+to\s+redress",
    max_lines=140,
    rows=(
        Row("BoD", r"board\s+of\s+directors|^\W*bod\b",
            _cells("NumberOfBoardOfDirectorsForRemunerationOrSalaryOrWages",
                   "MedianOfRemunerationOrSalaryOrWagesOfBoardOfDirectors")),
        Row("KMP", r"key\s+manag\w*\s+person\w*|^\W*kmp\b",
            _cells("NumberOfKeyManagerialPersonnelForRemunerationOrSalaryOrWages",
                   "MedianOfRemunerationOrSalaryOrWagesOfKeyManagerialPersonnel")),
        Row("Employees", r"employees\W*(?:\(\w{1,2}\)\W*)?other(?:\s+than\s+(?:the\s+)?(?:bod|board)\w*(?:\s+and\s+kmp)?)?",
            _cells("NumberOfEmployeesOtherThanBodAndKMPForRemunerationOrSalaryOrWages",
                   "MedianOfRemunerationOrSalaryOrWagesOfEmployeesOtherThanBodAndKMP"), total_line=True),
        Row("Workers", r"^\W*workers?\b|(?<=\s)workers?\W{0,2}(?=\s+(?:\d|-|–|nil|na\b|n\.a))",
            _cells("NumberOfWorkersForRemunerationOrSalaryOrWages",
                   "MedianOfRemunerationOrSalaryOrWagesOfWorkers"),
            before=r"gross\s+wages\s+paid\s+to\s+females|focal\s+point"),
        Row("FemaleWagesPct", r"gross\s+wages\s+paid\s+to\s+females?",
            (Cell("current", "PercentageOfGrossWagesPaidToFemaleToTotalWagesPaid", "percent"),
             Cell("previous", "PercentageOfGrossWagesPaidToFemaleToTotalWagesPaid", "percent", "previous"))),
    ),
)
