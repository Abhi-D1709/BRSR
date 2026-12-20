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
Final verify run at commit `41fbdca` (`data/verified_fy*.parquet`). Tools: `tools/extract.py`, `tools/verify.py` (ARCHITECTURE.md § Stage 2).

| Status | FY2025-26 (942 filings, 1,113,531 facts) | FY2024-25 (957 filings, 1,115,621 facts) |
|---|---|---|
| AMBIGUOUS | 73.7% (820,137) | 74.3% (828,533) |
| MATCH | 17.9% (199,870) | 17.9% (200,117) |
| NOT_FOUND | 7.9% (87,802) | 7.2% (79,768) |
| NO_PDF | 0.4% (4,623) | 0.5% (5,915) |
| SCALE_ERROR | 0.1% (1,099) | 0.1% (1,288) |

**NO_PDF (user to download manually):**
- FY2025-26: ALOKINDS, BANKBARODA, MAZDOCK, OFSS (annual report refers to a separate BRSR not on NSE).
- FY2024-25: ACCELYA, BOROLTD, PSB, RPSGVENT, SUNDARMHLD (all-blank pages).

**Suspect source documents (>50% NOT_FOUND)** — likely wrong/partial PDF (e.g. annual-report fallback, BRSR slice missed)
or extraction failure; not yet investigated:
- FY2025-26 (44): AADHARHFC ADANIPORTS APLLTD APOLLO BLUEDART CAPACITE CEIGALL CENTRALBK CUMMINSIND DBL DELHIVERY
  EQUITASBNK FINOPB GATEWAY GRASIM GRINDWELL GULFOILLUB HATSUN HINDOILEXP HPL JAMNAAUTO KAJARIACER KARURVYSYA LICHSGFIN
  LLOYDSME MARICO MPSLTD NATIONALUM NAVINFLUOR PETRONET PIDILITIND POLYPLEX SALASAR SHAREINDIA SUBROS SULA TATACONSUM TI
  TVSMOTOR VEDL VINATIORGA WABAG WELSPUNLIV WONDERLA
- FY2024-25 (36): ANANDRATHI BEML BORORENEW DCXINDIA DEEPAKFERT DELTACORP DIXON EQUITASBNK EXICOM FINOPB HDFCBANK HGS
  JAMNAAUTO MAHSEAMLES MASTEK MMTC MPSLTD NATCOPHARM NATIONALUM NH PCJEWELLER PFOCUS PTC PVSL RATEGAIN RHIM RTNINDIA
  SEQUENT SHARDACROP SHREECEM SINDHUTRAD STYLAMIND SYRMA TATACONSUM TATAMOTORS WABAG

**Next steps:**
1. Investigate the >50% NOT_FOUND filings (slice/source check).
2. Row/column-position matching to resolve AMBIGUOUS (mostly small integers).
3. Manual PDFs for the NO_PDF list.
4. Review SCALE_ERROR facts (~2.4k) as candidate XBRL unit errors; correct only on confirmed PDF evidence.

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
