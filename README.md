# BRSR XBRL ⇄ PDF reconciliation

Extracts a BRSR section from the **XBRL** filing, checks every value against the **PDF** (source of truth), and writes a CSV. Where the two differ, the PDF value wins, and the row is flagged.

## Usage
```
pip install -r requirements.txt
python run.py --symbol INFY --fy 2024-25                 # download from NSE + reconcile
python run.py --xbrl file.xml --pdf file.pdf             # local files
python run.py --xbrl file.xml --dump remuneration        # inspect XBRL tags (calibration)
pytest                                                   # synthetic end-to-end test
```
Output: `output/<SYMBOL>_remuneration.csv`. The exit code is 1 if any value is `MISMATCH` or `SCALE_ERROR`.

## Statuses
| status | meaning | final_value |
|---|---|---|
| MATCH | equal within PDF rounding | XBRL |
| SCALE_ERROR | XBRL/PDF ratio is about ×100 (lakh↔crore), ×1e5 (lakh), ×1e7 (crore), ×1e3, ×1e6 or ×10 | PDF |
| MISMATCH | other difference (typo) | PDF |
| NOT_REPORTED | row absent in PDF and XBRL = 0 (e.g. no workers) | 0 |
| XBRL_MISSING / PDF_NOT_FOUND | value in only one source | the available value (check PDF_NOT_FOUND rows by hand, usually a non-standard PDF layout) |

## Results so far (FY 2025-26, NSE)
| Symbol | Result |
|---|---|
| INFY | 17/17 match |
| TCS | 17/17 (workers: not reported) |
| RELIANCE | 17/17 match |
| ITC | **XBRL error**: % gross wages to females = 0 in XBRL, 11% in PDF |
| TATASTEEL | PDF has a non-standard layout (merged Employees & Workers, India/overseas split); 8 values need manual review |
| HDFCBANK | PDF link in the NSE listing returns 404 |

## Layout
- `brsr/xbrl.py`: generic XBRL instance parser (facts, contexts, dimensions, units)
- `brsr/pdf.py`: finds the section's pages, parses the table (falls back to text lines), and detects "₹ in lakh/crore" headers
- `brsr/units.py`: Indian number formats and lakh/crore/million scales
- `brsr/compare.py`: reconciliation and scale-error detection
- `brsr/sections/remuneration.py`: section definition (P5 EI-3). To add a section, add a module here with the same interface.
- `brsr/nse.py`: NSE filing list and download

## Known limits
- XBRL: matches exact NSE BRSR tags (`MedianOfRemunerationOrSalaryOrWagesOf…`, gender via `GenderAxis`). It falls back to keyword matching only if those tags are absent. `OtherGenderMember` is ignored.
- PDF: text-based. Handles ₹/lakh/crore headers, Indian digit grouping, footnote markers, NA/Nil/–, and Junior/Middle/Senior/Total sub-rows. Scanned (image) PDFs are not supported.
- NSE file links sometimes 404 on one archive host (.in/.com); both are tried.
