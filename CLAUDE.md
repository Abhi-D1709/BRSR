# CLAUDE.md — BRSR XBRL explorer (+ later PDF verification)

## Goal
Fresh start (Dec 2026). Stage 1 (done): extract BRSR XBRL for the top 1,000 NSE companies by market cap (mandatory
filers; list differs per FY) and show it in the SEBI format (Section A, B, C/P1-P9 tabs + compare + download).
Stage 2 (later): verify XBRL against the PDF (PDF = source of truth; XBRL often has lakh/crore/unit/tag errors).

## Rules (from the user)
- Work **directly on `main`**; commit + push after each change. Commit trailer:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and `Claude-Session: https://claude.ai/code/session_01CizcikV5c1VofAgVtUit93`.
- User prefers terse, token-efficient replies.
- **NSE only for now.** BSE's API (api.bseindia.com) returns Akamai "Access Denied" to scripts — do NOT try to
  bypass bot protection (an attempt was denied). BSE-only/missing files need manual download by the user.
- Don't put user's private data in external requests.
- **Keep the user's manual review workbooks separate**: never merge their hand-corrected values into `data/`.
- Prefer keeping XBRL over a doubtful PDF reading: correct XBRL only when PDF evidence is confirmed (see below).
- No vision/LLM fallback for now (user declined); no OCR.

## Layout / commands
See README.md. Pipeline: `python -m brsr.universe` -> `python tools/build.py` -> `streamlit run app.py`.
Layout is driven by SEBI's taxonomy presentation tree (`taxonomy/layout.json`), not hand-written specs: every XBRL
element lands under its Section/Principle automatically; facts the tree misses show under "Other values filed".
Column axis per table: first of `view.COL_AXES` present (gender, principle, benefit, ...); other axes are rows.

## Facts / gotchas
- Mandatory universe: FY2024-25 = mcap 28-Mar-2024; FY2025-26 = avg mcap Jul-Dec 2024 (NSE files in `brsr/universe.py`).
  Not modelled yet: LODR "continues to apply" rule for companies that drop out of the top 1,000.
- FY2024-25 XBRLs use taxonomy 2025-05-31, FY2025-26 use 2026-02-28; the 2026 taxonomy covers ~all older elements.
- XBRL percentages are fractions (0.6187); the dashboard shows x100. Text values may contain literal "\\n".
- NSE archive URLs flip between nseindia.com and nseindia.in; `nse.get` tries both.
- Exports must stream (`brsr/export.py`): a full FY is ~1.75M values; building it in memory (>3 GB) silently killed the app.
  Facts parquet is sorted by symbol with 50k-row groups so per-company / per-concept filtered reads stay cheap.
- Old PDF-verification code (pre-Dec-2026) is in git history (commit 99e9ba3) if verification is rebuilt.
