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

## Dashboard
```
pip install -r requirements.txt
streamlit run app.py            # opens http://localhost:8501
```
Views: **Overview** (KPIs, per-company verification %), **Company report** (BRSR-format tables with a status
badge per value; flagged cells show the XBRL figure), **Discrepancies** (filterable list of every XBRL error /
unreadable row, CSV export), **Download data** (final verified values; remuneration also as a wide table).

The dashboard reads `results/` (committed). Refresh it after a run:
```
tools/run_all.sh config/symbols.txt 4      # runs in 4 parallel batches, then tools/publish.py -> results/
```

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

## Results so far (FY 2025-26, NSE, 127 symbols)
109 processed, 18 skipped. 7144/7848 values (91.0%) agree; the rest are in `review.csv`.
OK = MATCH + NOT_REPORTED + BASIS_DIFF out of 72 values.

| Symbol | OK | flagged |
|---|---|---|
| INFY | 72 | 0 |
| TCS | 72 | 0 |
| RELIANCE | 72 | 0 |
| ITC | 66 | 6 |
| TATASTEEL | 60 | 12 |
| HDFCBANK | – | skipped: PDF 404 on NSE |
| WIPRO | 57 | 15 |
| HCLTECH | 67 | 5 |
| SBIN | 70 | 2 |
| ICICIBANK | 72 | 0 |
| BHARTIARTL | 64 | 8 |
| LT | 58 | 14 |
| MARUTI | 68 | 4 |
| SUNPHARMA | – | skipped: PDF 404 on NSE |
| HINDUNILVR | 62 | 10 |
| ASIANPAINT | 61 | 11 |
| ULTRACEMCO | 70 | 2 |
| NTPC | 60 | 12 |
| ONGC | 70 | 2 |
| COALINDIA | 57 | 15 |
| BAJFINANCE | 69 | 3 |
| TITAN | – | skipped: PDF 404 on NSE |
| JSWSTEEL | 72 | 0 |
| ADANIPORTS | 71 | 1 |
| DRREDDY | 65 | 7 |
| TMPV | 66 | 6 |
| TMCV | 63 | 9 |
| AXISBANK | 67 | 5 |
| KOTAKBANK | 69 | 3 |
| BAJAJFINSV | 70 | 2 |
| BAJAJ-AUTO | 65 | 7 |
| BEL | – | skipped: PDF 404 on NSE |
| CIPLA | 64 | 8 |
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
| SBILIFE | 64 | 8 |
| SHRIRAMFIN | 71 | 1 |
| TATACONSUM | 64 | 8 |
| TECHM | 66 | 6 |
| TRENT | 63 | 9 |
| APOLLOHOSP | 70 | 2 |
| ADANIENT | 68 | 4 |
| BPCL | – | skipped: no filing on NSE |
| ADANIGREEN | 60 | 12 |
| ADANIPOWER | 71 | 1 |
| AMBUJACEM | 72 | 0 |
| DMART | 60 | 12 |
| BANKBARODA | – | skipped: PDF 404 on NSE |
| BOSCHLTD | 64 | 8 |
| CANBK | 65 | 7 |
| CHOLAFIN | 68 | 4 |
| DABUR | 72 | 0 |
| DLF | – | skipped: PDF 404 on NSE |
| GAIL | 69 | 3 |
| GODREJCP | – | skipped: PDF 404 on NSE |
| HAVELLS | 62 | 10 |
| HAL | 72 | 0 |
| ICICIGI | 65 | 7 |
| IOC | 60 | 12 |
| INDIGO | – | skipped: PDF 404 on NSE |
| NAUKRI | 70 | 2 |
| LTIM | – | skipped: no filing on NSE |
| PIDILITIND | 72 | 0 |
| PFC | – | skipped: truncated PDF on NSE |
| SIEMENS | 69 | 3 |
| TATAPOWER | 71 | 1 |
| TORNTPHARM | 61 | 11 |
| VEDL | 71 | 1 |
| ABB | 71 | 1 |
| ADANIENSOL | – | skipped: no filing on NSE |
| BAJAJHLDNG | 67 | 5 |
| BRITANNIA | 70 | 2 |
| CGPOWER | 71 | 1 |
| ICICIPRULI | 70 | 2 |
| INDHOTEL | 72 | 0 |
| IRFC | 69 | 3 |
| JINDALSTEL | 62 | 10 |
| JSWENERGY | 68 | 4 |
| LICI | 62 | 10 |
| LODHA | 66 | 6 |
| MAXHEALTH | 56 | 16 |
| MOTHERSON | 62 | 10 |
| NHPC | 63 | 9 |
| PNB | – | skipped: PDF 404 on NSE |
| RECLTD | 64 | 8 |
| SHREECEM | 69 | 3 |
| SOLARINDS | 70 | 2 |
| TVSMOTOR | 62 | 10 |
| UNITDSPR | 56 | 16 |
| VBL | 66 | 6 |
| ZYDUSLIFE | 66 | 6 |
| HYUNDAI | – | skipped: no filing on NSE |
| SWIGGY | 70 | 2 |
| MAZDOCK | – | skipped: truncated PDF on NSE |
| HDFCAMC | 72 | 0 |
| POLYCAB | 68 | 4 |
| DIVISLAB | 68 | 4 |
| TORNTPOWER | 70 | 2 |
| PERSISTENT | 70 | 2 |
| COFORGE | 66 | 6 |
| MUTHOOTFIN | 69 | 3 |
| BHEL | 48 | 24 |
| INDUSTOWER | 67 | 5 |
| HINDZINC | 68 | 4 |
| ABCAPITAL | 70 | 2 |
| AUROPHARMA | 66 | 6 |
| LUPIN | 69 | 3 |
| MARICO | 68 | 4 |
| COLPAL | 72 | 0 |
| OFSS | – | skipped: PDF 404 on NSE |
| SBICARD | 69 | 3 |
| UNIONBANK | 66 | 6 |
| IDFCFIRSTB | 62 | 10 |
| YESBANK | 68 | 4 |
| ASHOKLEY | 72 | 0 |
| BHARATFORG | 51 | 21 |
| CUMMINSIND | 9 | 63 |
| TATAELXSI | 62 | 10 |

TATAMOTORS has demerged (TMPV, TMCV). CUMMINSIND's PDF is scanned (no text layer). Per-company overrides: TATASTEEL, APOLLOHOSP.

## Known limits
- Scanned (image) PDFs, or tables whose numbers aren't extractable text (e.g. ETERNAL), go to review.csv.
- Two-column pages are also read column-wise; heavily scrambled layouts (e.g. HUL KMP row) go to review.csv.
- BSE: its API (api.bseindia.com) returns Akamai 'Access Denied' to scripts, so filings NSE can't serve (HDFCBANK, SUNPHARMA, TITAN PDFs) must be downloaded manually and run with `--pdf/--xbrl/--name`.
- PPP intensity denominators vary between companies (per ₹ PPP, per USD, per million USD), so these rows are often flagged.
- NSE file links sometimes 404 on one archive host (.in/.com); both are tried.
