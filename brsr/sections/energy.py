"""Principle 6, Essential Indicator 1: Energy consumption and intensity."""
from ..spec import GAP, Section, two_years as R


def L(x):
    # optional unit between label and letter marker: "consumption – Gigajoules (A)"
    return r"[^()\n\d]{0,30}?\(\s*" + r"\s*\+\s*".join(x) + r"\s*\)"


SECTION = Section(
    name="energy",
    title="Energy consumption & intensity (P6 EI-1)",
    hint=r"details\s+of\s+total\s+energy\s+consumption|total\s+electricity\s+consumption\s*\(\s*A\s*\)",
    unit_kind="energy",
    end=r"designated\s+consumers|\bPAT\s+scheme|disclosures\s+related\s+to\s+water",
    rows=(
        R("RE_Electricity", r"electricity\b" + GAP + r"consumption\s*" + L("A"), "TotalElectricityConsumptionFromRenewableSources", "energy"),
        R("RE_Fuel", r"fuel\s+consumption\s*" + L("B"), "TotalFuelConsumptionFromRenewableSources", "energy"),
        R("RE_Other", r"energy\s+consumption\b" + GAP + r"other\s+sources\s*" + L("C"), "EnergyConsumptionThroughOtherSourcesFromRenewableSources", "energy"),
        R("RE_Total", r"total\s+energy\s+consum\w*" + GAP + L("ABC"), "TotalEnergyConsumedFromRenewableSources", "energy"),
        R("NRE_Electricity", r"electricity\b" + GAP + r"consumption\s*" + L("D"), "TotalElectricityConsumptionFromNonRenewableSources", "energy"),
        R("NRE_Fuel", r"fuel\s+consumption\s*" + L("E"), "TotalFuelConsumptionFromNonRenewableSources", "energy"),
        R("NRE_Other", r"energy\s+consumption\b" + GAP + r"other\s+sources\s*" + L("F"), "EnergyConsumptionThroughOtherSourcesFromNonRenewableSources", "energy"),
        R("NRE_Total", r"total\s+energy\s+consum\w*" + GAP + L("DEF"), "TotalEnergyConsumedFromNonRenewableSources", "energy"),
        R("Total", r"total\s+energy\s+consum\w*" + GAP + L("ABCDEF"), "TotalEnergyConsumedFromRenewableAndNonRenewableSources", "energy"),
        R("IntensityPerRupee", r"energy\s+intensity\s+per\s+rupee\b" + GAP + r"turnover", "EnergyIntensityPerRupeeOfTurnover", "intensity:energy", exclude=r"adjusted|\bppp\b|physical\s+output"),
        R("IntensityPPP", r"energy\s+intensity\s+per\b" + GAP + r"(?:adjusted|\bppp\b)", "EnergyIntensityPerRupeeOfTurnoverAdjustingForPurchasingPowerParity", "intensity:energy", exclude=r"physical\s+output"),
        R("IntensityPhysical", r"energy\s+intensity\s+in\s+terms?" + GAP + r"physical", "EnergyIntensityInTermOfPhysicalOutput", "physical:energy"),
    ),
)
