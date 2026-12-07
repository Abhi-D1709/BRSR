"""Section A, Q20 (Q18 in older formats): Employees and workers (incl. differently abled) at the end of the FY."""
from ..spec import Cell, Row, Section

G = "GenderAxis"
_H = r"(?im:^)\W*(?:[a-d]\s*[.)]\s*)?"
_Q = r"\s*(?:\((?!\s*including)[^)\n]{0,30}\)\s*)?"          # "(executives)", "(non-executives)"
EMP = r"employees" + _Q + r"(?:and\s+workers" + _Q + r")?\(\s*including\s+differently"
_BARE = r"(?im:^)\W*workers" + _Q + r":?[ \t]*(?m:$)"   # bare "WORKERS" / "Workers (non-executives)" sub-heading
# table heading "b. Workers (including ...)", but not the wrapped 2nd line of "a. Employees and / workers (including ..."
WRK = _H + r"(?<!and\n)(?<!and \n)workers" + _Q + r"\(\s*including|" + _BARE
DEMP = _H + r"differently[\s-]+abled\s+employees"
DWRK = _H + r"differently[\s-]+abled\s+workers|" + DEMP + r"[\s\S]*" + _BARE
_NUM = r"^\W*(?:\d{1,2}\W*)?"
LABELS = {"Permanent": _NUM + r"permanent\b", "OtherThanPermanent": r"other[\s-]+than[\s-]+permanent",
          "Total": _NUM + r"total\b"}


def _cells(num, pct, axis, member):
    out = [Cell("Total", num, "count", dims=((G, "GenderMember"), (axis, member)))]
    for g in ("Male", "Female"):
        d = ((G, f"{g}Member"), (axis, member))
        out += [Cell(f"{g}/Number", num, "count", dims=d), Cell(f"{g}/Pct", pct, "percent", dims=d)]
    return tuple(out)


def _table(prefix, who, num, pct, axis, after, before):
    rows = []
    for key, lab in LABELS.items():
        member = {"Permanent": f"Permanent{who}Member", "OtherThanPermanent": f"OtherThanPermanent{who}Member",
                  "Total": f"{who}Member"}[key]
        rows.append(Row(f"{prefix}_{key}", lab, _cells(num, pct, axis, member), after=after, before=before))
    return rows


_A1 = ("NumberOfEmployeesOrWorkersIncludingDifferentlyAbled", "PercentageOfEmployeesOrWorkersIncludingDifferentlyAbled",
       "DetailsOfEmployeesAndWorkersIncludingDifferentlyAbledAxis")
_A2 = ("NumberOfDifferentlyAbledEmployeesOrWorkers", "PercentageOfDifferentlyAbledEmployeesOrWorkers",
       "DetailsOFDifferentlyAbledEmployeesAndWorkersAxis")

SECTION = Section(
    name="workforce",
    title="Employees & workers incl. differently abled (Section A, Q20)",
    hint=EMP,
    end=r"participation\s*/\s*inclusion\s*/\s*representation\s+of\s+women",
    max_lines=140,
    rows=tuple(
        _table("Emp", "Employees", *_A1, after=None, before=WRK + "|" + DEMP)
        + _table("Wrk", "Workers", *_A1, after=WRK, before=DEMP)
        + _table("DAEmp", "Employees", *_A2, after=DEMP, before=DWRK)
        + _table("DAWrk", "Workers", *_A2, after=DWRK, before=r"participation\s*/\s*inclusion|turnover\s+rate")
    ),
)
