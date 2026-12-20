# CLAUDE.md — start here

BRSR XBRL explorer: downloads the BRSR **XBRL** filings of India's top 1,000 NSE-listed companies (by market cap)
and shows them in SEBI's BRSR format in a Streamlit dashboard. Stage 2 (in progress): verify XBRL against the PDF.

**Read next, only as needed:** `HANDOVER.md` (status, open issues, next steps) → `ARCHITECTURE.md` (how it works,
data schemas, where to change what). `README.md` = user-facing quick start. Don't read `data/` or `taxonomy/layout.json`
whole (large); query them with pandas / `json`.

## Rules (from the user — follow exactly)
- Work **directly on `main`**; commit + push after each change. Commit trailer:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and `Claude-Session: <current session URL>`.
- User wants **terse, token-efficient replies**.
- **NSE only.** BSE's API returns Akamai "Access Denied" to scripts — never try to bypass bot protection.
  BSE-only / missing files need manual download by the user.
- Don't put the user's private data in external requests.
- Keep the user's manual review workbooks separate: never merge hand-corrected values into `data/`.
- PDF verification (later): PDF is the source of truth, but correct an XBRL value only on confirmed PDF evidence.
- PDF extraction: Docling (layout + TableFormer models) or similar local tools allowed (user approved Dec 2026).
  No LLM extraction of values. Prefer the PDF text layer; OCR only for scanned pages.
- Agents: Opus orchestrates/reviews only; delegate implementation to Sonnet/Haiku subagents (parallel where possible).

## Commands
```
pip install -r requirements.txt
python -m brsr.universe          # data/universe.csv (top 1,000 per FY, from NSE ranking files)
python tools/build.py            # listing -> XBRL download (cached in data/xbrl/) -> data/facts_fy*.parquet, filings_fy*.csv
python tools/build.py --fy 2025-26 --limit 20     # quick partial run
python -m brsr.taxonomy          # rebuild taxonomy/layout.json from taxonomy/Taxonomy_BRSR_*.zip
python tools/extract.py --fy 2025-26 [--shard i/8] [--symbols A,B] [--limit N]   # PDF -> data/pdfcells/{fy}/ (needs requirements-extract.txt)
python tools/verify.py --fy 2025-26 [--symbols A,B]     # XBRL vs pdfcells -> data/verified_fy*.parquet
streamlit run app.py
```
No test suite yet. Verify changes by rendering a few companies (INFY, RELIANCE, TCS) and loading each app page
(headless Chromium + Playwright is available in cloud sessions; see ARCHITECTURE.md § Verifying).

## Invariants / gotchas (don't relearn these)
- Layout is **taxonomy-driven** (`taxonomy/layout.json` presentation trees), not hand-written per question.
  Fix display issues generically in `brsr/view.py`; per-table tweaks go through `view.COL_AXES`.
- Mandatory universe differs per FY: FY2024-25 = mcap on 28-Mar-2024; FY2025-26 = avg mcap Jul–Dec 2024 (SEBI LODR
  amendment Dec 2024). URLs in `brsr/universe.py`.
- XBRL percentages are fractions (0.6187 → shown 61.87%). Some text values contain a literal `\n` (backslash-n).
- Exports must **stream** (`brsr/export.py`): a full FY ≈ 1.75M values; building it in memory (>3 GB) silently
  killed the app. Never load a whole FY into a cached DataFrame in `app.py`.
- Facts parquet is sorted by symbol with 50k-row groups → `pd.read_parquet(filters=...)` per company/concept is cheap.
- NSE archive URLs flip between `nseindia.com` and `nseindia.in`; `nse.get` tries both.
- **The app must never import docling, torch or PyMuPDF** (extraction deps live in `requirements-extract.txt`; app reads only `verified_fy*.parquet`).
- Old PDF-verification code (pre Dec 2026) lives in git history at commit `99e9ba3` — reuse ideas from there for stage 2.
