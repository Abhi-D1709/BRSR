"""Principle 6, Essential Indicator 3: Water withdrawal, consumption and intensity."""
from ..spec import GAP, Section, two_years as R

SECTION = Section(
    name="water",
    title="Water withdrawal & consumption (P6 EI-3)",
    hint=r"water\s+withdrawal\s+by\s+source",
    unit_kind="water",
    end=r"water\s+discharge(?:d)?\s+by\s+destination|details\s+related\s+to\s+water\s+discharged",
    rows=(
        R("SurfaceWater", r"\([ivx]{1,3}\)\s*surface\s+water|^\W*surface\s+water", "WaterWithdrawalBySurfaceWater", "water"),
        R("Groundwater", r"\([ivx]{1,3}\)\s*ground\s*water|^\W*ground\s*water", "WaterWithdrawalByGroundwater", "water"),
        R("ThirdParty", r"third[\s-]*party\s+(?:water|vendors?|supply|sources?)", "WaterWithdrawalByThirdPartyWater", "water"),
        R("Seawater", r"sea\s*water\s*/?\s*desalinated", "WaterWithdrawalBySeawaterOrDesalinatedWater", "water"),
        R("Others", r"\([ivx]{1,3}\)\s*others|^\W*others\b", "WaterWithdrawalByOthers", "water"),
        R("TotalWithdrawal", r"total\s+volume\s+of\s+water\s+withdrawal", "TotalVolumeOfWaterWithdrawal", "water"),
        R("TotalConsumption", r"total\s+volume\s+of\s+water\s+consumption", "TotalVolumeOfWaterConsumption", "water"),
        R("IntensityPerRupee", r"water\s+intensity\s+per\s+rupee\b" + GAP + r"turnover", "WaterIntensityPerRupeeOfTurnover", "intensity:water", exclude=r"adjusted|\bppp\b|physical\s+output"),
        R("IntensityPPP", r"water\s+intensity\s+per\b" + GAP + r"(?:adjusted|\bppp\b)", "WaterIntensityPerRupeeOfTurnoverAdjustingForPurchasingPowerParity", "intensity:water", exclude=r"physical\s+output"),
        R("IntensityPhysical", r"water\s+intensity\s+in\s+terms?" + GAP + r"physical", "WaterIntensityInTermOfPhysicalOutput", "physical:water"),
    ),
)
