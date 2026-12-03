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

## Results so far (FY 2025-26, NSE, 26 companies)
OK = MATCH + NOT_REPORTED + BASIS_DIFF out of 72 values.

| Symbol | OK | flagged | main findings |
|---|---|---|---|
| INFY | 72 | 0 |  |
| TCS | 72 | 0 |  |
| RELIANCE | 72 | 0 |  |
| ITC | 60 | 12 | female wages % = 0; intensity units/scale |
| TATASTEEL | 60 | 12 | Scope 1/2 unit; intensity per ₹ = 0; PPP ×10⁶ (*override) |
| HDFCBANK | – | – | skipped: PDF 404 on NSE |
| WIPRO | 59 | 13 | remuneration cross-referenced (manual); water consumption −11 |
| HCLTECH | 68 | 4 | employee median filed in lakh (15 vs 14.83 lakh) |
| SBIN | 70 | 2 |  |
| ICICIBANK | 72 | 0 |  |
| BHARTIARTL | 64 | 8 |  |
| LT | 58 | 14 | PPP field holds per-rupee value |
| MARUTI | 69 | 3 | GHG intensity tags shifted |
| SUNPHARMA | – | – | skipped: PDF 404 on NSE |
| HINDUNILVR | 62 | 10 | per-rupee intensities filed per ₹ crore; KMP row needs manual check |
| ASIANPAINT | 62 | 10 | PPP intensities ×10⁷–10⁹ |
| ULTRACEMCO | 72 | 0 |  |
| NTPC | 62 | 10 | water withdrawal (−3M kl), water intensity tags shifted, energy/₹ |
| ONGC | 71 | 1 |  |
| COALINDIA | 55 | 17 | current-year energy/water/GHG differ |
| BAJFINANCE | 69 | 3 |  |
| TITAN | – | – | skipped: PDF 404 on NSE |
| JSWSTEEL | 72 | 0 |  |
| ADANIPORTS | 71 | 1 | workers 833 vs 883 |
| DRREDDY | 67 | 5 | third-party water PY −6 |
| TATAMOTORS | – | – | demerged: use TMPV / TMCV (below) |
| TMPV | 66 | 6 | medians filed in ₹ lakh, rounded (21 vs 20.6 lakh) |
| TMCV | 61 | 11 | medians filed in ₹ lakh, rounded; GHG PPP/physical rows need manual check |

Only TATASTEEL needed a per-company override; all other layouts are handled generically.

## Known limits
- Scanned (image) PDFs are not supported.
- Two-column pages are also read column-wise; heavily scrambled layouts (e.g. HUL KMP row) go to review.csv.
- BSE: its API (api.bseindia.com) returns Akamai 'Access Denied' to scripts, so filings NSE can't serve (HDFCBANK, SUNPHARMA, TITAN PDFs) must be downloaded manually and run with `--pdf/--xbrl/--name`.
- PPP intensity denominators vary between companies (per ₹ PPP, per USD, per million USD), so these rows are often flagged.
- NSE file links sometimes 404 on one archive host (.in/.com); both are tried.
