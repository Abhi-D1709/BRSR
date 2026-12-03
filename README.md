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

## Results so far (FY 2025-26, NSE: Nifty 50 + 25 Nifty Next 50, 77 symbols)
64 processed, 13 skipped. 4216/4608 values (91.5%) agree; the rest are in `review.csv`.
OK = MATCH + NOT_REPORTED + BASIS_DIFF out of 72 values.

| Symbol | OK | flagged |
|---|---|---|
| INFY | 72 | 0 |
| TCS | 72 | 0 |
| RELIANCE | 72 | 0 |
| ITC | 66 | 6 |
| TATASTEEL | 60 | 12 |
| HDFCBANK | – | skipped: PDF 404 on NSE |
| WIPRO | 59 | 13 |
| HCLTECH | 69 | 3 |
| SBIN | 70 | 2 |
| ICICIBANK | 72 | 0 |
| BHARTIARTL | 64 | 8 |
| LT | 58 | 14 |
| MARUTI | 69 | 3 |
| SUNPHARMA | – | skipped: PDF 404 on NSE |
| HINDUNILVR | 62 | 10 |
| ASIANPAINT | 62 | 10 |
| ULTRACEMCO | 72 | 0 |
| NTPC | 62 | 10 |
| ONGC | 71 | 1 |
| COALINDIA | 55 | 17 |
| BAJFINANCE | 69 | 3 |
| TITAN | – | skipped: PDF 404 on NSE |
| JSWSTEEL | 72 | 0 |
| ADANIPORTS | 71 | 1 |
| DRREDDY | 67 | 5 |
| TMPV | 68 | 4 |
| TMCV | 62 | 10 |
| AXISBANK | 68 | 4 |
| KOTAKBANK | 57 | 15 |
| BAJAJFINSV | 70 | 2 |
| BAJAJ-AUTO | 64 | 8 |
| BEL | – | skipped: PDF 404 on NSE |
| CIPLA | 66 | 6 |
| EICHERMOT | 56 | 16 |
| ETERNAL | 33 | 39 |
| GRASIM | 71 | 1 |
| HDFCLIFE | 68 | 4 |
| HEROMOTOCO | 70 | 2 |
| HINDALCO | – | skipped: PDF 404 on NSE |
| INDUSINDBK | 72 | 0 |
| JIOFIN | 65 | 7 |
| M&M | 66 | 6 |
| NESTLEIND | – | skipped: PDF 404 on NSE |
| POWERGRID | 62 | 10 |
| SBILIFE | 65 | 7 |
| SHRIRAMFIN | 71 | 1 |
| TATACONSUM | 64 | 8 |
| TECHM | 61 | 11 |
| TRENT | 65 | 7 |
| APOLLOHOSP | 64 | 8 |
| ADANIENT | 68 | 4 |
| BPCL | – | skipped: no filing on NSE |
| ADANIGREEN | 60 | 12 |
| ADANIPOWER | 69 | 3 |
| AMBUJACEM | 72 | 0 |
| DMART | 58 | 14 |
| BANKBARODA | – | skipped: PDF 404 on NSE |
| BOSCHLTD | 62 | 10 |
| CANBK | 65 | 7 |
| CHOLAFIN | 69 | 3 |
| DABUR | 72 | 0 |
| DLF | – | skipped: PDF 404 on NSE |
| GAIL | 69 | 3 |
| GODREJCP | – | skipped: PDF 404 on NSE |
| HAVELLS | 62 | 10 |
| HAL | 72 | 0 |
| ICICIGI | 67 | 5 |
| IOC | 60 | 12 |
| INDIGO | – | skipped: PDF 404 on NSE |
| NAUKRI | 70 | 2 |
| LTIM | – | skipped: no filing on NSE |
| PIDILITIND | 72 | 0 |
| PFC | – | skipped: truncated PDF on NSE |
| SIEMENS | 70 | 2 |
| TATAPOWER | 71 | 1 |
| TORNTPHARM | 63 | 9 |
| VEDL | 71 | 1 |

TATAMOTORS has demerged; its filings are under TMPV and TMCV. Only TATASTEEL needs a per-company override.

## Known limits
- Scanned (image) PDFs, or tables whose numbers aren't extractable text (e.g. ETERNAL), go to review.csv.
- Two-column pages are also read column-wise; heavily scrambled layouts (e.g. HUL KMP row) go to review.csv.
- BSE: its API (api.bseindia.com) returns Akamai 'Access Denied' to scripts, so filings NSE can't serve (HDFCBANK, SUNPHARMA, TITAN PDFs) must be downloaded manually and run with `--pdf/--xbrl/--name`.
- PPP intensity denominators vary between companies (per ₹ PPP, per USD, per million USD), so these rows are often flagged.
- NSE file links sometimes 404 on one archive host (.in/.com); both are tried.
