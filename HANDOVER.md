# HANDOVER — status as of 2026-12-07

## Done
- **Table-reader trial (32 hard filings)**: tagged structure 99% accurate but only ~4/32 PDFs have real table tags;
  Docling 75% coverage / 95% acc; XBRL-anchored coordinates 53% / 95%. Alone each was right only ~65-75% when overruling
  XBRL; consensus (2 independent readings) 91% (misses only split-line layouts GOPAL/RAJRATAN). Implemented as
  `brsr/tablereaders.reconcile` (workforce post-pass, Docling only for filings with unconfirmed cells), status PDF_UNCONFIRMED.
- `brsr/checks.py`: all reviewer checks (Error + Review, incl. cross-year) used by publish (`check`/`review` columns on final
  values) and by `tools/xbrl_excel.py` (results/BRSR_employees_workers_XBRL_only.xlsx = XBRL values only, all filers incl.
  79 whose PDF is missing, with findings). Verdict "Doesn't add up" whenever a check fails (was hidden behind "corrected").
- **Arithmetic pass (user's 2nd workbook, 896 flagged items)**: 591 of 620 errors were introduced by PDF misreads overriding
  consistent XBRL. Added rule (2) in `check_arithmetic` (XBRL fits all identities given other final values, PDF does not ->
  keep XBRL) and a `check` column (all of the user's per-row checks). Applied with `tools/recheck.py` (no PDF re-read).
  Inconsistencies in final values: 650 -> 318; every Error-level item in the user's list is now resolved or in `check`.
  Not covered: "Large change between years" (cross-FY).
- **v4 re-run**: Calibri glyph-id decoding (`brsr/fontfix.py`, e.g. ACCELYA FY24-25 now read: permanent 1,241 vs XBRL 1,282),
  `XBRL_INCONSISTENT` status (PDF unreadable + XBRL totals don't add up), workforce rows end at Q21/Q22, `(cid:N)` tokens never
  parsed as numbers. Fixed a bug where PDF_NOT_FOUND notes were dropped. Non-Calibri glyph fonts (e.g. HLEGLAS) still unreadable.
- **v2 re-run (both FYs)** after user's manual review workbook (765 corrections, kept separate — not merged into results):
  fixes = 4-digit headcounts no longer dropped as years (except 2019-2027), row window cut at table end, unmatched rows
  prefer the section's page, workforce arithmetic check (`brsr/sections/workforce.py: check_arithmetic`), % > 100 rejected.
  Vs user's corrected cells: wrong 757 -> 278 (527 fixed, 48 newly wrong). Other sections: +73 verified, no losses in controls.
  Remaining misses: shipping cos (shore + floating tables), scanned/garbled PDFs, PDFs whose own columns don't add up.
- **2026-12-07: added `workforce` section (Section A Q20, 60 values) and ran FY 2025-26 + FY 2024-25** for all NSE filers
  (7 parallel cloud shards, ~20 min). Results in `results/` (fy column); see README table. Employees/workers: 92–93% agree,
  ~1,300 XBRL errors/yr corrected (e.g. PRECAM contract workers 829 in XBRL vs 0 in PDF). Known gap: 2-column pages where
  the table is interleaved with Q21/Q22 (e.g. WESTLIFE) and bare 'N.A.' tables.
- Pipeline verifies 4 BRSR sections (72 values/company): Remuneration (P5 EI-3), Energy (P6 EI-1), Water (P6 EI-3), GHG (P6 EI-7).
- **Full NSE run, FY 2025-26** (`output/full`, published to `results/`, commit 3f74d97):
  - 1,261 filers listed by NSE; **1,180 verified**, 81 not verifiable.
  - 84,960 values; **85.6% agree** with PDF.
  - XBRL errors corrected with PDF value: 5,258 (MISMATCH 3,223, SCALE_ERROR 811, UNIT_MISMATCH 729, MISTAGGED 495) in 915 companies.
  - XBRL_MISSING (in PDF, not tagged in XBRL; PDF used): 1,021 — sparse XBRL filers (e.g. AXITA, BFINVEST, JSFB).
  - PDF_NOT_FOUND (row unreadable; XBRL kept, manual review): 5,967.
  - Companies ≥90% / 75–90% / <75% verified: 620 / 389 / 171 (62 below 50%).
- Top-127 (Nifty 50 + next ~77) alone: 109 verified, 91.0% agree.
- Streamlit dashboard (`app.py`) verified with full data (screenshots OK, no exceptions).
- Deployment: user to deploy via share.streamlit.io (repo `Abhi-D1709/BRSR`, private, branch `main`, file `app.py`,
  Python 3.12). Claude cannot log into the user's Streamlit account.

## Not verifiable (81) — reasons
- 66: PDF 404 on NSE archive (e.g. HDFCBANK, SUNPHARMA, TITAN, BEL, HINDALCO, NESTLEIND, BANKBARODA, DLF, GODREJCP, INDIGO, PNB, OFSS, AUBANK, SUZLON …)
- 12: truncated PDF on NSE (e.g. PFC, MAZDOCK)
- 3: missing link / not a PDF / corrupt
Full list: `results/summary.csv` rows with result != "ok". Could be filled from BSE only via manual download (`run.py --xbrl --pdf --name`).

## Confirmed real XBRL error examples (for demos)
Kotak (median ₹6.46 lakh filed as crore, ×100; employees 43,842 vs 43,482), Tata Steel (Scope 1/2 in million t tagged MtCO2e),
ITC (female wages % = 0), HCL/DMart/Tata Consumer/TMPV/TMCV (medians filed in rounded lakh), HUL/Eicher (per-crore intensity tagged per ₹),
Asian Paints (PPP ×1e7–1e9), Torrent Pharma (million m³ tagged kl), Adani Ports (workers 833 vs 883).

## Known parser gaps (left in manual review)
- Heavily wrapped / multi-column tables: BHEL, Bharat Forge, United Spirits, Max Healthcare, ICICI Lombard (BoD split in 3 rows).
- Eternal: table numbers not extractable as text. Cummins: scanned PDF.
- Wipro remuneration cross-references another page. HUL KMP row scrambled.
- Physical-output intensity rows not labelled "physical output" (e.g. TechM "per employee headcount").

## Suggested next steps
1. Triage the 171 companies <75% (start with the 62 <50%): group PDF_NOT_FOUND by row/company, find common layout
   patterns, add generic fixes; re-run controls; re-run full with `tools/bulk.py` (resumable — delete `output/full/<SYM>.csv`
   for companies to redo, or use a new --out) then commit `results/`.
2. Add more BRSR sections the same way (spec file in `brsr/sections/`, add to `SECTIONS`, labels in `app.py` ROWS/SECTIONS).
3. BSE / the 81 gaps: only with user-downloaded files.
4. Optional: previous-year columns for remuneration; CI test for controls.
