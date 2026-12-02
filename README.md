# BRSR XBRL ⇄ PDF reconciliation (NSE)

Extracts BRSR data from the **XBRL** filing and checks every value against the **PDF** (source of truth). Where the two disagree, the PDF value wins and the row is flagged.

## Usage
```
pip install -r requirements.txt
python run.py --symbol INFY TCS ITC                      # latest NSE filings, all sections
python run.py --symbol INFY --fy 2025-26 --section energy ghg
python run.py --xbrl f.xml --pdf f.pdf --name ACME       # local files
python run.py --xbrl f.xml --dump Scope1                 # inspect XBRL tags
pytest
```
Output goes to `output/`:
- `<SYMBOL>.csv`: every value, with its section, row, column, status, XBRL value as filed and its unit, XBRL value in base units, PDF value, final value, PDF page and note
- `review.csv`: only the rows a person should look at (errors, low confidence, per-company layout rules)

## Sections (`brsr/sections/`)
| name | BRSR item | base unit |
|---|---|---|
| remuneration | P5 EI-3: median remuneration by gender (BoD, KMP, employees, workers) and % gross wages paid to females | ₹, %, headcount |
| energy | P6 EI-1: energy by renewable/non-renewable source, totals, intensities | GJ |
| water | P6 EI-3: water withdrawal by source, consumption, intensities | kl |
| ghg | P6 EI-7: Scope 1 and 2 emissions, intensities | tCO2e |

To add a section, write a module that lists its rows. Each row needs a PDF label regex and its XBRL cells (tag, period, dimensions, kind), in PDF column order. No engine changes are needed.

## How matching works (`brsr/engine.py`)
1. Find the section in the PDF, then the text window for each row. Labels may wrap across lines, and numbers can sit between parts of a label.
2. Convert PDF numbers and XBRL values to base units. The PDF unit comes from headers or inline text (lakh/crore, GJ/MJ/TJ/PJ, kl/million kl/ML, t/kt/Mt, per ₹ crore). The XBRL unit comes from each fact's declared unit (TJ, MJ, ktCO2e, …).
3. Look for the XBRL values in the row, in column order, allowing for PDF rounding.

| status | meaning | final_value |
|---|---|---|
| MATCH | equal within rounding | XBRL |
| UNIT_MISMATCH | XBRL holds the PDF number as printed, but tagged with a different unit (e.g. PDF "64 million tonnes" filed as 64 MtCO2e) | PDF |
| SCALE_ERROR | off by ×10/100/1000/lakh/million/crore | PDF |
| MISMATCH | other difference (typo, 0 instead of a value) | PDF |
| NOT_REPORTED | XBRL is 0 or missing and the PDF has no figure | 0 |
| PDF_NOT_FOUND | the row couldn't be located in the PDF | XBRL (review) |

`confidence=low` means the PDF value was taken by position, not confirmed.

## Per-company layout rules
`config/overrides.json`: symbol → section → row → `label` / `occurrence` / `note`. Example: Tata Steel's PDF merges "Employees & Permanent Workers" and splits India from overseas. Rows with an override always appear in `review.csv`.

## Results so far (FY 2025-26, NSE)
| Symbol | remuneration | energy | water | ghg | flagged |
|---|---|---|---|---|---|
| INFY | 18/18 | 24/24 | 20/20 | 10/10 | none |
| TCS | 18/18 | 24/24 | 20/20 | 10/10 | none |
| RELIANCE | 18/18 | 24/24 | 20/20 | 10/10 | none |
| ITC | 16/18 | 20/24 | 18/20 | 6/10 | % female wages 0 in XBRL (PDF 11%/10%); PPP & physical-output intensities tagged with wrong units (TJ, ktCO2e, per ₹) |
| TATASTEEL | 18/18* | 22/24 | 20/20 | 2/10 | Scope 1/2 filed as 64/5 "MtCO2e" (PDF: million tonnes); intensity per ₹ = 0 in XBRL; energy PPP intensity ×10⁶ |

\* via override (non-standard layout). HDFCBANK: the PDF link in NSE's listing returns 404.

## Known limits
- Scanned (image) PDFs are not supported.
- PPP intensity denominators vary between companies (per ₹ PPP, per USD, per million USD), so these rows are often flagged.
- NSE file links sometimes 404 on one archive host (.in/.com); both are tried.
