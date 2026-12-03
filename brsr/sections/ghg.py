"""Principle 6, Essential Indicator 7: Scope 1 & 2 GHG emissions and intensity."""
from ..spec import GAP, Section, two_years as R

S12 = r"total\s+scope\s*(?:1|I)\s+and\s+scope\s*(?:2|II)\s+emissions?\b"   # "Scope I" typo seen (Grasim)
SECTION = Section(
    name="ghg",
    title="GHG emissions Scope 1 & 2 (P6 EI-7)",
    hint=r"details\s+of\s+greenhouse\s+gas\s+emissions|total\s+scope\s*1\s+emissions",
    unit_kind="ghg",
    end=r"scope\s*3\s+emissions|project\s+related\s+to\s+reducing|details\s+related\s+to\s+waste",
    rows=(
        R("Scope1", r"total\s+scope\s*1\s+emissions", "TotalScope1Emissions", "ghg"),
        R("Scope2", r"total\s+scope\s*2\s+emissions", "TotalScope2Emissions", "ghg"),
        R("IntensityPerRupee", S12 + GAP + r"\brupee\b", "TotalScope1AndScope2EmissionsIntensityPerRupeeOfTurnover", "intensity:ghg", exclude=r"adjusted|\bppp\b|physical\s+output"),
        R("IntensityPPP", S12 + GAP + r"(?:adjusted|\bppp\b)", "TotalScope1AndScope2EmissionsIntensityPerRupeeOfTurnoverAdjustedForPurchasingPowerParity", "intensity:ghg", exclude=r"physical\s+output"),
        R("IntensityPhysical", S12 + GAP + r"physical\s+output", "TotalScope1AndScope2EmissionsIntensityInTermOfPhysicalOutput", "physical:ghg"),
    ),
)
