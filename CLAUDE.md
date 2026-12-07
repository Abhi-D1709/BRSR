# CLAUDE.md — BRSR XBRL-vs-PDF verification

## Goal
Indian listed companies file BRSR reports as **PDF (source of truth)** and **XBRL** (often has typos: lakh/crore,
wrong units, shifted tags). Extract data from XBRL, verify every value against the PDF, use the PDF value when they differ.

## Rules (from the user)
- Work **directly on `main`**; commit + push after each change. Commit trailer:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and `Claude-Session: https://claude.ai/code/session_01CizciiS2zAUysk6PXLN8cJ`.
- User prefers terse, token-efficient replies.
- **NSE only for now.** BSE's API (api.bseindia.com) returns Akamai "Access Denied" to scripts — do NOT try to
  bypass bot protection (an attempt was denied). BSE-only/missing files need manual download by the user.
- Don't put user's private data in external requests.

## Layout
| Path | Purpose |
|---|---|
| `brsr/xbrl.py` | XBRL parser → `Fact` (concept, value, unit, dims, period) |
| `brsr/units.py` | number parsing (Indian grouping, Nil/NA), lakh/crore/million scale, energy/water/GHG unit factors, `per_denominator`, XBRL unit factors |
| `brsr/spec.py` | declarative `Cell`, `Row` (label regex, exclude, occurrence, before, total_line), `Section`; `GAP` regex for wrapped labels |
| `brsr/sections/*.py` | section specs: `remuneration`, `energy`, `water`, `ghg` (exact SEBI XBRL tag names) |
| `brsr/engine.py` | PDF text (pdftotext pre-filter → pdfplumber on candidate pages; 2-column split fallback), row windows, matching, statuses |
| `brsr/nse.py` | NSE API: session/cookies, `list_all()` bulk listing, `use_listing()`, `download()` (.com/.in hosts, %PDF/%%EOF checks) |
| `run.py` | CLI: `--symbol ...`, `--xbrl/--pdf/--name`, `--section`, `--dump KEYWORD`, `--listing`, `--skip-done`, `--out` |
| `tools/bulk.py` | **full runs**: thread pool downloads + process pool parsing, resumable, writes summary/review, publishes `results/` |
| `tools/listing.py` | fetch NSE bulk listing → `data/_listing.json` + `config/symbols_all_fy<..>.txt` |
| `tools/publish.py` | merge output dirs → `results/values.csv`, `results/summary.csv` (dashboard data, committed) |
| `tools/run_all.sh` | older batch runner (superseded by bulk.py) |
| `app.py` + `.streamlit/config.toml` | Streamlit dashboard (Overview, Company report, Discrepancies, Download) |
| `config/overrides.json` | per-company layout rules (TATASTEEL, APOLLOHOSP) |
| `tests/` | synthetic XBRL/PDF fixtures; `python -m pytest -q tests` (4 tests) |
| `data/`, `output/` | gitignored downloads / run outputs |

## Commands
```
python tools/listing.py 2025                                           # refresh list of FY2025-26 filers
python tools/bulk.py config/symbols_all_fy2025-26.txt --out output/full   # ~63 min, 4 cores; resumable
python run.py --symbol INFY TCS --out output/x                          # ad-hoc
python run.py --xbrl f.xml --dump Scope                                 # inspect XBRL facts
streamlit run app.py
```
Helper used during triage (recreate in scratchpad if needed): print PDF text around a regex via
`brsr.engine.page_texts(glob('data/SYM/*.pdf')[0])`.

## Matching logic (engine.match_row) — order
1. In-order match of XBRL values against numbers in the row's text window (`_close`: within PDF rounding, ratio 0.5–2;
   bare 0/Nil only matches 0; "0.00" may match tiny values).
2. XBRL rounded/truncated vs PDF; large-value last-decimal noise; intensity significant-digit rounding (`_sig_close`).
3. Intensity basis: PDF per ₹ crore/lakh/million → MATCH; PPP on other basis → BASIS_DIFF.
4. UNIT_MISMATCH (XBRL = printed number but units differ). If PDF states no unit → MATCH (low) assuming XBRL unit.
5. SCALE_ERROR (×10^k). 6. Positional fallback → MISMATCH / XBRL_MISSING / NOT_REPORTED / PDF_NOT_FOUND.
Post-pass: MISTAGGED (XBRL value equals another row's PDF value). final_value = XBRL for MATCH/NOT_REPORTED/BASIS_DIFF/PDF_NOT_FOUND, else PDF.

## Lessons / gotchas
- Prefer generic parser fixes over overrides; add an override only for truly odd layouts.
- Always re-run control companies (INFY, RELIANCE, TCS, ICICIBANK = all OK) after engine changes.
- Common PDF quirks handled: rupee glyphs (` I J R H D ₹) incl. glued to numbers; glued footnote digits ("withdrawal76");
  "'000 GJ", "million GJ/m³/tCO2e", kgCO2e, "l/Rupee"; roman numerals; 2-column pages; units only in a note below the table;
  "Scope I"; year tokens ("FY 25-26"); list markers ("1.", "31st", "1Details").
- Don't edit `tools/run_all.sh` while it runs (bash reads scripts incrementally).
- Scanned PDFs (no text layer, e.g. CUMMINSIND) are labelled, not OCR'd (OCR errors would create false flags).
