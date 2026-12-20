# Handover — status as of 20 Dec 2026

## Done (stage 1)
- Fresh rebuild (Dec 2026); old PDF-verification project scrapped (history: commit `99e9ba3`).
- Top-1,000 universe per FY from NSE's official ranking files (`data/universe.csv`):
  903 companies in both FYs, 97 change each year.
- XBRL downloaded and parsed:

| FY | Parsed | No XBRL on NSE | Download failed | Matched by name (symbol changed) |
|---|---|---|---|---|
| 2024-25 | 957 | 43 | 0 | 4 |
| 2025-26 | 946 | 52 | 2 (HTTP 404) | 3 |

- Dashboard (`streamlit run app.py`): left nav (Coverage, Section A, B, P1–P9, Compare, Download), FY + company on top,
  BRSR-format tables (CY and PY side by side), per-company CSV, bulk download (streamed zip; fixed an out-of-memory crash).
- Everything is on `main`.

## Stage 2 status (PDF verification)
- Built: `tools/extract.py` → `data/pdfcells/`, `tools/verify.py` → `data/verified_fy*.parquet`, dashboard badges +
  Verification page (ARCHITECTURE.md § Stage 2).
- Extraction is running in 8 parallel cloud sessions (`--shard i/8`), both FYs. Only 9 FY2025-26 filings were done when the
  UI was built (RELIANCE, TCS, INFY, ITC, BHARTIARTL, ICICIBANK, LICI, SBIN, HINDUNILVR); others show "not yet verified".
  After extraction: merge `data/pdfcells/`, run `python tools/verify.py --fy 2025-26` (and 2024-25), commit parquet.
- Open: (a) AMBIGUOUS ≈ 70% of facts, mostly small integers; confirming them needs row/column-position matching.
  (b) NOT_FOUND is mostly values the PDF doesn't print. (c) HDFCBANK FY2025-26 PDF returns 404 (status NO_PDF).

## Known gaps / open issues
1. **Missing filings** (43 / 54): no BRSR XBRL on NSE — likely BSE-only, late, or renamed. Listed on the Coverage page.
   BSE can't be scripted (bot protection); user must download manually if needed.
2. **2 FY2025-26 XBRL links return 404** on NSE (see `status` in `data/filings_fy2025-26.csv`); retry later with `tools/build.py --fy 2025-26`.
3. **Continuing-applicability rule** not modelled: LODR keeps BRSR mandatory for companies that drop out of the top 1,000
   (until out for 3 consecutive years). Voluntary filers (in `nse_listing.csv`) are also excluded.
4. FY2024-25 filings use taxonomy 2025-05-31; layout uses 2026-02-28. A couple of old elements aren't in the tree →
   shown under "Other values filed".
5. `WhetherInformationAvailableInPublicDomain` (P7 public policy table) isn't placed by the layout → "Other values filed".
6. XBRL errors are shown as filed (e.g. INFY CSR turnover tagged INR but is ₹ crore). Fixing these is stage 2.
7. No automated tests.
8. Deployment target not confirmed (earlier versions ran on Streamlit Cloud; keep memory < ~1 GB).

## Next steps (suggested order)
1. Stage 2: finish extraction for all companies, regenerate `verified_fy*.parquet` (see Stage 2 status).
2. Model the continuing-applicability rule (needs FY2023-24 ranking + prior lists).
3. Small pytest suite: `xbrl.parse` on a fixture, `view.blocks` table shapes (Q20, Section B), export memory/row counts.
4. Retry the 404 downloads; add FY2026-27 when filings start (mid-2027).

## Decisions (and why)
- **Taxonomy-driven layout** instead of hand-coded sections: covers all ~1,500 elements, survives taxonomy updates.
- **Nested P1–P9 under Section C** (now as sidebar items) — user proposed tabs per section/principle; accepted.
- **Raw values in downloads**, formatted values on screen (percent ×100, Indian grouping).
- **Wide downloads split per section**: one table for all sections would have ~10,000 columns.
- **Parquet in git** (~20 MB/FY) so the dashboard runs without re-downloading; raw XML (~1.4 GB) is gitignored.

- Annual-report fallback (26 FY2025-26 BRSR 404s): `nse.annual_report_url`; may differ from the separately filed BRSR PDF (e.g. TITAN, HDFCBANK re-filed Sep 2026). Verified rows from it carry the annual-report URL (`pdf_url`).
