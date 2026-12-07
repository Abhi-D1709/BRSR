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
| `brsr/spec.py` | declarative `Cell`, `Row` (label regex, exclude, occurrence, before, after, total_line), `Section`; `GAP` regex for wrapped labels |
| `brsr/sections/*.py` | section specs: `workforce` (Sec A Q20), `remuneration`, `energy`, `water`, `ghg` (exact SEBI XBRL tag names) |
| `brsr/fontfix.py` | decode `(cid:N)` Calibri glyph ids (fonts without ToUnicode); only if ~all ids are known Calibri glyphs |
| `brsr/tablereaders.py` | Q20 table readers (tagged structure, Docling, XBRL-anchored coordinates) + consensus `reconcile` |
| `brsr/checks.py` | employees/workers arithmetic + plausibility checks (Error/Review, cross-year) on any value set |
| `brsr/engine.py` | PDF text (pdftotext pre-filter → pdfplumber on candidate pages; 2-column split fallback), row windows, matching, statuses |
| `brsr/nse.py` | NSE API: session/cookies, `list_all()` bulk listing, `use_listing()`, `download()` (.com/.in hosts, %PDF/%%EOF checks) |
| `run.py` | CLI: `--symbol ...`, `--xbrl/--pdf/--name`, `--section`, `--dump KEYWORD`, `--listing`, `--skip-done`, `--out` |
| `tools/bulk.py` | **full runs**: thread pool downloads + process pool parsing, resumable, writes summary/review, publishes `results/` |
| `tools/listing.py` | NSE listing by submission-date range (all FYs) → `data/_listing.json` + `config/symbols_all_fy<..>.txt`; `config/shards/` = split lists for parallel sessions |
| `tools/recheck.py` / `tools/xbrl_excel.py` | re-apply workforce post-pass to outputs / XBRL-only Excel with all findings |
| `tools/publish.py` | merge `output/fyYYYY-YY*` dirs → `results/values.csv.gz`, `results/summary.csv` with `fy` column (dashboard data, committed) |
| `tools/run_all.sh` | older batch runner (superseded by bulk.py) |
| `app.py` + `.streamlit/config.toml` | Streamlit dashboard (Overview, Company report, Discrepancies, Download) |
| `config/overrides.json` | per-company layout rules (TATASTEEL, APOLLOHOSP) |
| `tests/` | synthetic XBRL/PDF fixtures; `python -m pytest -q tests` (4 tests) |
| `data/`, `output/` | gitignored downloads / run outputs |

## Commands
```
python tools/listing.py 2025 2024                                      # FY2025-26 + FY2024-25 filer lists
python tools/bulk.py config/shards/fy2025-26_1of4.txt --out output/fy2025-26 --fy 2025-26 --no-publish   # ~15 min/shard
python tools/publish.py output/fy2025-26 output/fy2024-25 output/shards/*   # dir names must contain fyYYYY-YY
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
- NSE list API: without dates returns latest FY only; `from_date/to_date` (submission dates) returns all FYs.
- Parallel runs: one cloud session per shard (CPU-bound, 4 cores each); shards push `output/` CSVs to `claude/shard-*` branches.
- Scanned PDFs (no text layer, e.g. CUMMINSIND) are labelled, not OCR'd (OCR errors would create false flags).
