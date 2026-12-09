# HANDOVER — status as of 2026-12-08

## Current state (published on `main`, commit 7ccc1cc = "v5")
- 5 BRSR sections, 132 values per company-year, **FY 2025-26 and FY 2024-25**, all NSE filers:
  `workforce` (Section A Q20 employees/workers incl. differently abled, 60 values), `remuneration` (P5 EI-3),
  `energy` (P6 EI-1), `water` (P6 EI-3), `ghg` (P6 EI-7).
- `results/values.csv.gz` (every value, `fy` column, `check`/`review` columns for workforce), `results/summary.csv`,
  `results/employees_workers.csv` (wide Q20 table + flags/checks/review),
  `results/BRSR_employees_workers_XBRL_only.xlsx` (XBRL values only, no PDF, all 2,490 filings incl. 79 whose PDF is
  missing on NSE, with every finding of `brsr/checks.py`; regenerate with `python tools/xbrl_excel.py`).
- Dashboard `app.py`: FY selector; Download page has `verdict` (Correct / Wrong in XBRL – corrected from PDF /
  Not verified / Doesn't add up) and `error` columns, also in the wide employees table.

| | FY 2025-26 | FY 2024-25 |
|---|---|---|
| Filers on NSE / verified | 1,263 / 1,194 | 1,229 / 1,222 |
| All sections agree with PDF | 90.0% | 88.7% |
| Employees/workers agree | 95.1% | 94.0% |
| Employees/workers corrected (consensus) | 144 in 24 cos | 166 in 27 cos |
| PDF_UNCONFIRMED (XBRL kept) | 426 | 420 |
| PDF_NOT_FOUND (XBRL kept) | 2,944 | 3,793 |

Not verifiable (~70 + 7): PDF 404 / truncated on NSE (e.g. BEL, DLF, SUNPHARMA, INDIGO, GRAPHITE FY24-25). NSE archive
is flaky: a re-run often recovers a few — always retry `result != ok` symbols before publishing.

## v6 additions (2026-12-08)
- (P5 EI-1 training extraction was replaced: the user wanted P5 EI-2. hrtraining.py deleted; publish drops sections
  that are no longer registered.)
- Annual-report fallback (`nse.annual_report`) when the BRSR PDF is 404/truncated; both archive hosts tried for
  truncated PDFs; `.PDF` uppercase handled. Recovered 72 filings: verified now 1,261/1,263 (FY25-26) and
  1,229/1,229 (FY24-25). Not verifiable: HONASA (XBRL 404), BORORENEW (no PDF/XBRL link in NSE record).
- Engine: pages pdfminer can't lay out fall back to pdftotext (VIJAYA).
- Earlier outputs are rebuilt from results/values.csv.gz for publishing (publish merges per section).

## v7 (2026-12-08): minimum wages (P5 EI-2), section `minwage`
- 120 values per filing: Employees/Workers × Permanent/Other than permanent × sub-total/Male/Female × CY/PY ×
  Total, Equal to MW (No., %), More than MW (No., %). XBRL: NumberOf/PercentageOfEmployeesOrWorkersRelatedToMinimumWages
  with MinimumWagesEmployeesAndWorkersAxis × GenderAxis × MinimumWagesAxis.
- Post-pass (`minwage.reconcile` + `check_arithmetic`): positional reader (exactly 10 figures per row; headings take
  effect at the next Male line; repeated header without "Workers" = workers table; wrapped "Other than / permanent").
  Correct XBRL only when line parser + positional agree, or positional row adds up; a lone reading → PDF_UNCONFIRMED
  unless the PDF value fits the arithmetic and XBRL doesn't. No sub-total line → PDF Male + Female (MATCH if XBRL
  equals it; MISMATCH only if both rows were read twice and add up). PDF Male + Female ≠ sub-total → PDF_UNCONFIRMED,
  "PDF table doesn't add up … review manually" (user's Option 2). Table printed per entity (MFSL) → no corrections.
- `results/minwage_vs_q20.csv` + dashboard page "Min wages vs Q20": Total vs Q20 Male/Female/Total (CY vs same FY,
  PY vs previous FY filing); "Not reported in min-wage table" when both XBRL and PDF are nil. Review only.
- Run: 7 shards (this session + 6 sibling sessions) with `bulk.py --section minwage`, outputs on
  `claude/v8mw-shard-*` branches (v8: wrapped-label fix, e.g. ACE); final run v10 (`claude/v10mw-shard-*`) adds: labels carrying another table's figures ignored, reader stops at end of table, PDF combining employees & workers in one category → no corrections (ADANIPOWER, CHENNPETRO, HEXATRADEX). v6hr/v7mw/v8mw/v9mw/v10mw shard branches can be deleted.

## How the employees/workers table is decided (most important lesson)
User's reviews showed the old line parser's PDF readings were the main error source: of 620 arithmetic errors in final
values, 591 were introduced by PDF misreads overriding correct XBRL. Untouched XBRL is ~99.8% right.
1. Line parser (`engine.py`) gives a first reading.
2. `brsr/tablereaders.reconcile` (workforce post-pass): readers = tagged PDF structure (`pdfinfo -struct-text`),
   XBRL-anchored word coordinates, Docling (IBM TableFormer; only for filings with unconfirmed cells), each filtered to
   rows that add up. Verified if any reader finds the XBRL value; **corrected only if 2 independent readings agree**
   (2 table readers, or 1 table reader + line parser); never when the PDF repeats the table by scope (shore/fleet,
   standalone/consolidated); else `PDF_UNCONFIRMED` (XBRL kept, note lists readings).
3. `workforce.check_arithmetic`: keeps XBRL when the PDF value breaks row/column totals or % while XBRL fits; % > 100
   rejected; "tag shifted" for headcounts needs an exact match; `XBRL_INCONSISTENT` when PDF unreadable and XBRL doesn't add up.
4. `tools/publish.py` runs `brsr/checks.py` on final values (all FYs): Error checks (M+F≠Total, Perm+Other≠Total,
   % vs count/Total, % with Total 0, % outside 0-100, non-integer, DA > all staff, no employees) and Review checks
   (other-gender gap, large change between years, female-share shift, same figures both years, Total=100,
   Other repeats Permanent, Workers repeats Employees, DA > 10%).
Trial on 32 hard filings: corrections right 91% (was 67%); remaining wrong ones are split-line layouts (GOPAL, RAJRATAN).

## User's review workbooks (kept separate — never merge manual values into results)
- Batch 5 (765 manual corrections), "all errors flagged", "errors and CSV markings": every automatic check in them is
  covered by `check`/`review`. Not detectable automatically: hand PDF comparisons (CUPID, ZENSARTECH, AVANTEL,
  AUTOAXLES, TATATECH misprint/scope), JCHAC first-CSV counts.
- Scoring helpers lived in the session scratchpad (not in repo): target = workbook cells with status OK/Corrected/Verified;
  for "Partly*" rows only cells in the correction log; "Not corrected*" rows excluded (they hold old misreads).

## Known gaps
- Q20: shore + fleet tables (GESHIP, SCI), split lines (GOPAL, RAJRATAN), PDFs that don't add up (TATATECH, CUPID),
  scanned/garbled non-Calibri fonts (HLEGLAS, CUMMINSIND) → PDF_UNCONFIRMED / PDF_NOT_FOUND.
- Other 4 sections still use only the line parser (no table readers / consensus yet). Heavily wrapped / multi-column
  tables: BHEL, Bharat Forge, United Spirits, Max Healthcare, ICICI Lombard; Eternal (no text); Wipro cross-ref; HUL KMP.
- Tagged-structure reader only works where PDFs have real table tags (~10% of filings, not 55% as first sampled).

## Suggested next steps
1. Extend table readers + consensus to remuneration/energy/water/ghg (same pattern: map reader tables to the section rows).
2. Optional vision fallback (Claude reading the table page image, accepted only if it adds up) for scanned/garbled PDFs —
   needs an Anthropic API key; user declined for now.
3. Multi-table layouts: sum shore + fleet tables when the XBRL equals their sum.
4. Housekeeping: delete leftover `claude/v2..v5-shard-*` branches on GitHub (Claude can't delete branches here).
5. BSE / NSE-404 filings: only with user-downloaded files (`run.py --xbrl --pdf --name`).

## Confirmed real XBRL error examples (for demos)
Kotak (median ₹6.46 lakh filed as crore, ×100), Tata Steel (Scope 1/2 million t tagged MtCO2e), ITC (female wages % = 0),
HCL/DMart/Tata Consumer/TMPV/TMCV (medians in rounded lakh), HUL/Eicher (per-crore intensity tagged per ₹),
Asian Paints (PPP ×1e7–1e9), Torrent Pharma (million m³ tagged kl), PRECAM (829 contract workers in XBRL vs 0 in PDF),
ACCELYA FY24-25 (permanent employees 1,282 in XBRL vs 1,241 in PDF).

## Deployment
User deploys via share.streamlit.io (repo `Abhi-D1709/BRSR`, private, branch `main`, `app.py`, Python 3.12).
`requirements.txt` = dashboard; `requirements-pdf.txt` (docling) only for extraction runs.
