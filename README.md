# BRSR XBRL explorer (NSE, top 1,000 by market cap)

Downloads the BRSR **XBRL** filings of the companies that must file BRSR (top 1,000 NSE companies by market cap)
and shows them in the SEBI BRSR format. PDF verification comes later.

Developers / AI agents: start with `CLAUDE.md`, then `HANDOVER.md` and `ARCHITECTURE.md`.

## Who must file (per FY)
| BRSR FY | Ranking used (NSE file) |
|---|---|
| 2024-25 | Market cap as on 28-Mar-2024 |
| 2025-26 | Average market cap 1-Jul-2024 to 31-Dec-2024 (SEBI LODR amendment, Dec 2024) |
| 2026-27 | Average market cap 1-Jul-2025 to 31-Dec-2025 |

## Run
```
pip install -r requirements.txt
python -m brsr.universe        # data/universe.csv: top 1,000 per FY
python tools/build.py          # NSE listing -> XBRL download (data/xbrl/, cached) -> data/facts_fy*.parquet + filings_fy*.csv
streamlit run app.py
```
`python -m brsr.taxonomy` rebuilds `taxonomy/layout.json` from the SEBI taxonomy zip in `taxonomy/`.

## Layout
| Path | Purpose |
|---|---|
| `brsr/universe.py` | top-1,000 lists from NSE ranking files |
| `brsr/nse.py` | NSE BRSR listing API + downloads |
| `brsr/xbrl.py` | XBRL instance -> facts (concept, dims, CY/PY/PPY, value, unit) |
| `brsr/taxonomy.py` | SEBI BRSR taxonomy -> `taxonomy/layout.json` (sections, question order, labels, types) |
| `brsr/export.py` | low-memory downloads: parquet batches -> labelled CSVs streamed into a zip (long, or wide per section); Excel only for small selections |
| `brsr/view.py` | lays out one company's facts per section/principle (questions + tables, as in the format) |
| `app.py` | dashboard: Coverage, Section A, Section B, Section C (P1-P9), Compare companies, Download data |
| `data/` | `universe.csv`, `nse_listing.csv`, `filings_fy*.csv` (status per company), `facts_fy*.parquet` |

## PDF check (stage 2)
Tables show a small badge beside each value checked against the filing's PDF: ✓ matches (hover for the page), ⚠ the PDF
differs by a unit factor (crore/lakh/million), ? not found in the PDF. Toggle with *Show PDF check* in the sidebar. The
**Verification** page lists status counts and, per company, the ⚠/? rows with links to the PDF page. Only companies
processed so far are covered.
