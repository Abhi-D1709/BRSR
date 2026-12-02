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
| XBRL_MISSING / PDF_NOT_FOUND | value in only one source | the available value (check PDF_NOT_FOUND rows by hand) |

## Layout
- `brsr/xbrl.py`: generic XBRL instance parser (facts, contexts, dimensions, units)
- `brsr/pdf.py`: finds the section's pages, parses the table (falls back to text lines), and detects "₹ in lakh/crore" headers
- `brsr/units.py`: Indian number formats and lakh/crore/million scales
- `brsr/compare.py`: reconciliation and scale-error detection
- `brsr/sections/remuneration.py`: section definition (P5 EI-3). To add a section, add a module here with the same interface.
- `brsr/nse.py`: NSE filing list and download

## Known limits
- `www.nseindia.com` blocks cloud/datacenter IPs (Akamai), so run the `--symbol` mode from a normal network.
- XBRL tags are matched by keyword patterns (category, gender, median, number), not by exact taxonomy names. Check them on real filings with `--dump`.
