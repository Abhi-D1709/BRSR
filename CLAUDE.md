# CLAUDE.md — BRSR XBRL-vs-PDF verification

## Goal
Indian listed companies file BRSR reports as **PDF (source of truth)** and **XBRL** (often has typos: lakh/crore,
wrong units, shifted tags). Extract data from XBRL, verify every value against the PDF, use the PDF value when they differ.

## Rules (from the user)
- Work **directly on `main`**; commit + push after each change. Commit trailer:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and `Claude-Session: https://claude.ai/code/session_01CizciiSRo9wmvPM2KnBeaF`.
- User prefers terse, token-efficient replies.
- **NSE only for now.** BSE's API (api.bseindia.com) returns Akamai "Access Denied" to scripts — do NOT try to
  bypass bot protection (an attempt was denied). BSE-only/missing files need manual download by the user.
- Don't put user's private data in external requests.
- **Keep the user's manual review workbooks separate**: never merge their hand-corrected values into `results/`.
- Prefer keeping XBRL over a doubtful PDF reading: correct XBRL only when PDF evidence is confirmed (see below).
- No vision/LLM fallback for now (user declined); no OCR.

## Layout
| Path | Purpose |
|---|---|
| `brsr/xbrl.py` | XBRL parser → `Fact` (concept, value, unit, dims, period) |
| `brsr/units.py` | number parsing (Indian grouping, Nil/NA), lakh/crore/million scale, energy/water/GHG unit factors, `per_denominator`, XBRL unit factors |
| `brsr/spec.py` | declarative `Cell`, `Row` (label regex, exclude, occurrence, before, after, total_line), `Section`; `GAP` regex for wrapped labels |
| `brsr/sections/*.py` | section specs: `workforce` (Sec A Q20), `remuneration`, `energy`, `water`, `ghg`, `hrtraining` (P5 EI-1; own positional reader + arithmetic post-pass) (exact SEBI XBRL tag names) |
| `brsr/crosscheck.py` | P5 EI-1 Total column vs Q20 headcounts (CY vs same FY, PY vs previous FY filing) → `results/hrtraining_vs_q20.csv`; `fill_from_q20` (run by publish): training Total (A)/(C) printed 0/'-' but Q20 has the headcount → Q20 figure, Total row + % recomputed, status `Q20_FILLED` ("not from the PDF") |
| `brsr/fontfix.py` | decode `(cid:N)` Calibri glyph ids (fonts without ToUnicode); only if ~all ids are known Calibri glyphs |
| `brsr/tablereaders.py` | Q20 table readers (tagged structure, Docling, XBRL-anchored coordinates) + consensus `reconcile` |
| `brsr/checks.py` | employees/workers arithmetic + plausibility checks (Error/Review, cross-year) on any value set |
| `brsr/engine.py` | PDF text (pdftotext pre-filter → pdfplumber on candidate pages; 2-column split fallback), row windows, matching, statuses |
| `brsr/nse.py` | NSE API: session/cookies, `list_all()` bulk listing, `use_listing()`, `download()` (.com/.in hosts, %PDF/%%EOF checks; if the BRSR PDF is 404/truncated, falls back to the same FY's annual report `AR_*.pdf` from `/api/annual-reports`, rec `pdf_source`) |
| `run.py` | CLI: `--symbol ...`, `--xbrl/--pdf/--name`, `--section`, `--dump KEYWORD`, `--listing`, `--skip-done`, `--out` |
| `tools/bulk.py` | **full runs**: thread pool downloads + process pool parsing, resumable, writes summary/review (+`pdf_source`); `--fy`, `--section`, `--no-publish` |
| `tools/listing.py` | NSE listing by submission-date range (all FYs) → `data/_listing.json` + `config/symbols_all_fy<..>.txt`; `config/shards/` = split lists for parallel sessions |
| `tools/recheck.py` / `tools/xbrl_excel.py` | re-apply workforce post-pass to outputs / XBRL-only Excel with all findings |
| `tools/publish.py` | merge output dirs (FY from `fyYYYY-YY` in dir name; per company-year **and section** the newest file wins, so section-only runs add to full runs; summary counts recomputed) → `results/values.csv.gz`, `summary.csv`, `employees_workers.csv`, `hrtraining_vs_q20.csv`; runs `brsr/checks.py` → `check`/`review` columns |
| `tools/run_all.sh` | older batch runner (superseded by bulk.py) |
| `app.py` + `.streamlit/config.toml` | Streamlit dashboard (FY selector; Overview, Company report, Discrepancies, Download with `verdict`/`error`) |
| `requirements.txt` / `requirements-pdf.txt` | dashboard deps / extraction extras (docling) |
| `HANDOVER.md` | current status, results, gaps, next steps |
| `config/overrides.json` | per-company layout rules (TATASTEEL, APOLLOHOSP) |
| `tests/` | synthetic XBRL/PDF fixtures; `python -m pytest -q tests` (4 tests) |
| `data/`, `output/` | gitignored downloads / run outputs |

## Commands
```
pip install -r requirements.txt -r requirements-pdf.txt               # docling needed for workforce table readers
python tools/listing.py 2025 2024                                      # FY2025-26 + FY2024-25 filer lists
python tools/bulk.py config/shards/fy2025-26_1of4.txt --out output/v5_fy2025-26 --fy 2025-26 --no-publish   # ~35-50 min/shard
python tools/publish.py output/v5_fy2025-26 output/v5_fy2024-25 output/v5shards/*   # dir names must contain fyYYYY-YY
python tools/recheck.py <output dirs>                                   # re-apply workforce arithmetic rules without PDFs
python tools/xbrl_excel.py                                              # XBRL-only Q20 Excel with all findings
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
Post-pass: MISTAGGED (XBRL value equals another row's PDF value; headcounts need an exact match).
final_value = XBRL for MATCH/NOT_REPORTED/BASIS_DIFF/PDF_NOT_FOUND/PDF_UNCONFIRMED/XBRL_INCONSISTENT, else PDF.

## Workforce (Q20) extra passes — `Section.post(records, pdf)`
1. `tablereaders.reconcile`: readers = tagged structure (`pdfinfo -struct-text`), XBRL-anchored word coordinates,
   Docling (only if cells still unconfirmed); rows must add up. Verified if any reader finds XBRL; corrected only when
   2 independent readings agree (2 table readers or 1 + line parser), never if the PDF repeats the table by scope
   (shore/fleet, standalone/consolidated); else `PDF_UNCONFIRMED`.
2. `workforce.check_arithmetic`: keep XBRL when the PDF value breaks totals/% and XBRL fits; % > 100 rejected;
   `XBRL_INCONSISTENT` when PDF unreadable and XBRL doesn't add up.
3. Publish: `brsr/checks.py` → `check` (Error) / `review` columns; dashboard verdict "Doesn't add up" if any check fails.

## Lessons / gotchas
- Prefer generic parser fixes over overrides; add an override only for truly odd layouts.
- Always re-run control companies (INFY, RELIANCE, TCS, ICICIBANK = all OK) after engine changes; also check the other
  sections' statuses don't change.
- Single PDF readings are unreliable for tables (any lone reader was right only ~65-75% when overruling XBRL); require
  agreement. Evaluate changes against the user's verified cells, excluding their "Not corrected" rows (old misreads).
- Garbled text `(cid:N)` = Calibri glyph ids → `fontfix.decode`; other fonts stay unreadable (never parse cid tokens as numbers).
- Bare 4-digit headcounts (1990, 2040) are numbers, not years (except 2019-2027).
- Common PDF quirks handled: rupee glyphs (` I J R H D ₹) incl. glued to numbers; glued footnote digits ("withdrawal76");
  "'000 GJ", "million GJ/m³/tCO2e", kgCO2e, "l/Rupee"; roman numerals; 2-column pages; units only in a note below the table;
  "Scope I"; year tokens ("FY 25-26"); list markers ("1.", "31st", "1Details").
- Don't edit `tools/run_all.sh` while it runs (bash reads scripts incrementally).
- NSE list API: without dates returns latest FY only; `from_date/to_date` (submission dates) returns all FYs.
- Parallel runs: this session runs shard 1 (`config/shards/`), 6 sibling cloud sessions (sonnet) run the rest and push
  `output/` CSVs to `claude/vN-shard-*` branches; collect with `git archive <branch> output/vN_fyYYYY-YY | tar -x`,
  retry `result != ok` symbols locally (NSE archive is flaky; bulk.py on a list rewrites that dir's summary.csv — include
  the whole shard list), publish, archive sibling sessions. Claude can't delete remote branches here; ask the user.
- Scanned PDFs (no text layer, e.g. CUMMINSIND) are labelled, not OCR'd (OCR errors would create false flags).
