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

The dashboard reads `results/` (committed; `values.csv.gz` + `summary.csv`, with an `fy` column). Sidebar picks the FY.
Refresh it after a run:
```
python tools/listing.py 2025 2024                                           # FY2025-26 + FY2024-25 symbol lists
python tools/bulk.py config/symbols_all_fy2024-25.txt --out output/fy2024-25 --fy 2024-25 --no-publish
python tools/publish.py output/fy2025-26 output/fy2024-25                   # FY read from dir name
```
Faster: split into `config/shards/*.txt` and run each shard in its own cloud session (~20 min for both years on 7 machines).

## Sections (`brsr/sections/`)
| name | BRSR item | base unit |
|---|---|---|
| workforce | Section A Q20: employees & workers (incl. differently abled), permanent / other than permanent / total, by gender (no. and %) | headcount, % |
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

## Results (all NSE BRSR filers, 5 sections, 132 values per company-year)
| | FY 2025-26 | FY 2024-25 |
|---|---|---|
| Filers listed on NSE | 1,263 | 1,229 |
| Verified (rest: PDF 404 / truncated on NSE) | 1,193 | 1,220 |
| Values checked | 157,476 | 161,040 |
| Agree with PDF | 89.4% | 88.2% |
| XBRL errors corrected with PDF value | 5,813 in 936 cos | 5,936 in 963 cos |
| Present in PDF, not tagged in XBRL | 1,030 | 1,655 |
| PDF row not readable (XBRL kept, review) | 9,798 | 11,416 |
| Employees/workers table: agree | 94.0% | 93.2% |
| Employees/workers: XBRL errors corrected | 432 in 91 cos | 334 in 91 cos |
| Employees/workers: values failing an arithmetic check (`check` column) | 650 in 79 cos | 515 in 62 cos |
| Employees/workers: PDF read fails table arithmetic, XBRL kept (low confidence) | 696 (both FYs) | |
| Employees/workers: PDF unreadable and XBRL totals don't add up (XBRL_INCONSISTENT) | 0 | 7 |

Employees/workers checks: a flagged PDF reading that breaks both its row (Total = Male + Female) and column
(Total = Permanent + Other) while the XBRL figure satisfies them is treated as a PDF misread (XBRL kept,
`confidence=low`). Percentages > 100 read from the PDF are rejected.
Employees/workers table readers (`brsr/tablereaders.py`): besides the line parser, the table is read from the PDF's
tagged structure (`pdfinfo -struct-text`), by IBM Docling (TableFormer; `pip install -r requirements-pdf.txt`), and from
word coordinates with column positions learnt from the XBRL values. A cell is verified if any reader finds the XBRL value;
it is corrected only when two independent readings agree on a different value (rows that add up only; never when the
PDF splits the table by scope, e.g. shore/fleet); otherwise XBRL is kept as `PDF_UNCONFIRMED`.
Arithmetic arbitration: a flagged PDF reading is also replaced by XBRL (low confidence) when, given the table's other
final values, the XBRL figure satisfies every identity (Total = Male + Female, Total = Permanent + Other, % = count / Total)
and the PDF reading does not. Every workforce value carries a `check` column listing the arithmetic rules its final value
still breaks (Male + Female vs Total, Permanent + Other vs Total, % vs count/Total, % with Total 0, % outside 0-100,
non-integer headcount, differently abled > all staff, no employees). `tools/recheck.py` re-applies these rules to run
outputs without re-reading PDFs.
PDFs whose Calibri fonts lack a ToUnicode map (text shows as `(cid:N)`) are decoded by `brsr/fontfix.py`.

Per-company overrides: TATASTEEL, APOLLOHOSP. TATAMOTORS has demerged (TMPV, TMCV).

## Known limits
- Scanned (image) PDFs, or tables whose numbers aren't extractable text (e.g. ETERNAL), go to review.csv.
- Two-column pages are also read column-wise; heavily scrambled layouts (e.g. HUL KMP row) go to review.csv.
- BSE: its API (api.bseindia.com) returns Akamai 'Access Denied' to scripts, so filings NSE can't serve (HDFCBANK, SUNPHARMA, TITAN PDFs) must be downloaded manually and run with `--pdf/--xbrl/--name`.
- PPP intensity denominators vary between companies (per ₹ PPP, per USD, per million USD), so these rows are often flagged.
- NSE file links sometimes 404 on one archive host (.in/.com); both are tried.
