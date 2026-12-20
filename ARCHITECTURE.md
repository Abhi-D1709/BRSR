# Architecture

## Data flow
```
NSE ranking xlsx ──► brsr/universe.py ──► data/universe.csv (fy, rank, symbol, company, mcap_cr, basis)
NSE BRSR listing API ─┐
                      ├─► tools/build.py ──► data/nse_listing.csv, data/filings_fy<FY>.csv (one row per top-1000 co.)
XBRL files (nsearchives)┘        │  brsr/nse.py (fetch)  brsr/xbrl.py (parse)
                                 └─► data/xbrl/<FY>/<SYMBOL>.xml (cache, gitignored) ──► data/facts_fy<FY>.parquet
SEBI taxonomy zip ──► brsr/taxonomy.py ──► taxonomy/layout.json
facts + layout ──► brsr/view.py (one company, one section → headings/tables/text) ──► app.py (Streamlit)
facts (batches) ──► brsr/export.py (streamed zip / small Excel) ──► app.py Download page
```

## Modules (≈1,200 lines total)
| File | What it does | Key names |
|---|---|---|
| `brsr/universe.py` | Reads NSE ranking files, top 1,000 per FY. `RANKINGS` maps BRSR FY → (basis text, xlsx URL). Add a new FY here. | `ranking`, `top`, `RANKINGS`, `TOP_N` |
| `brsr/nse.py` | NSE session/cookies, `list_filings(from,to)` (all BRSR filings by submission date, all FYs), `get(url)` with retries + .com/.in host swap. | `list_filings`, `get` |
| `brsr/xbrl.py` | Parses an XBRL instance into fact dicts; labels periods CY/PY/PPY relative to `DateOfEndOfFinancialYear`. | `parse` |
| `tools/build.py` | Pipeline. Picks the latest filing per company for the FY (match by symbol, else normalised company name), downloads with 8 threads, parses, writes parquet + status CSV. Resumable (cache). | `listing`, `select`, `fetch`, `main` |
| `brsr/taxonomy.py` | Builds `layout.json` from the SEBI taxonomy package; `layout()` / `label()` accessors. `GROUPS` maps role code //100 → tab (10=A, 11=B, 12..20=P1..P9). | `build`, `layout`, `label`, `GROUP_TITLES` |
| `brsr/view.py` | Renders one company × one section into blocks following the presentation tree. | `blocks`, `fmt`, `fy_label`, `COL_AXES`, `concept_groups`, `unshown` |
| `brsr/export.py` | Low-memory exports (parquet batches → labelled CSV in a zip; wide = one CSV per section); Excel ≤ 200k values. | `long_zip`, `wide_zip`, `excel`, `count`, `long_frame` |
| `app.py` | Streamlit UI. Left sidebar = page nav; top = FY + company selectors. | `render`, `PAGES` |

## Data schemas
**`data/facts_fy<FY>.parquet`** (one row per XBRL fact; ~1.7M rows/FY, ~20 MB):
`symbol, concept` (taxonomy element local name), `dims` (JSON `{"Axis": "Member"|typed value}` sorted, `""` if none),
`start, end` (context dates), `value` (string as filed), `unit` (`INR`, `pure`, `kl`, `GJ`, `tCO2e`, …),
`decimals`, `period` (`CY`/`PY`/`PPY`, else the end date).

**`data/filings_fy<FY>.csv`** (exactly 1,000 rows/FY): `fy, rank, symbol, company, mcap_cr, nse_symbol, matched_by`
(`symbol`/`name`/empty), `submitted, revised, xbrl_url, pdf_url, status` (`ok` / `no XBRL filing on NSE` /
`download failed…` / `parse failed…`), `facts` (count).

**`data/nse_listing.csv`**: raw NSE listing (all FYs filed since 01-Apr-2024, incl. voluntary filers) + `fy`.

**`taxonomy/layout.json`**: `source` (zip name), `groups` (tab titles), `roles` (`{roleId: {code, title, group}}`),
`trees` (`{roleId: [ {c: concept, pl?: preferredLabel, k: [children]} ]}` — presentation order), `labels`
(`{concept: {label: text}}`), `types` (`text|textblock|boolean|percent|integer|decimal|monetary|date`), `abstract` (list).
Only main roles (code % 100 == 0, plus both Section B roles) have trees; "Details of…" sub-roles exist only in the
definition linkbase.

## How a section is rendered (`view.blocks`)
Walks the main role's tree for the group:
- Abstract node → heading (depth = level; the root is skipped, the page shows its own title).
- Node with a `…Table` child and/or `…LineItems` child → a **table**: axes = `…Axis` children of the Table node
  (or inferred from the facts' dims when the tree has no Table node, e.g. CSR projects); line items = leaves under
  LineItems. The first axis in `COL_AXES` present becomes the columns (Gender, Principle P1–P9, Benefit, Training,
  Minimum wages, Location); all other axes become rows. Row members are ordered children-before-parent so totals
  come after their parts (SEBI format); the domain member is labelled "Total". Typed members (`…Domain12`) show as `12`.
  Multiple periods → `FY 2025-26 · …` column prefixes. Item labels shortened to `No.` / `%` when a column axis exists.
- Other concepts → collected into a 2-column "Disclosure | FY | FY | Unit" table; text blocks or values > 300 chars
  → expandable text blocks.
- Headings with nothing under them are pruned. `Company.used` records every (concept, dims) shown; `app.render`
  lists the rest of the section's facts under "Other values filed" so nothing is silently dropped.

Display formatting (`view.fmt`): booleans → Yes/No; percent ×100; ≥1,000 → Indian grouping (2 dp max). Downloads keep raw values.

## App (`app.py`)
Pages: Coverage (status of all 1,000), Section A, Section B, P1–P9, Compare companies (one concept × dims × period
across companies, read via parquet `filters` on `concept`), Download data (FYs × sections × all/chosen companies,
long or wide, zipped CSV or Excel). Caching: `st.cache_data` only on small things (filings CSV, one company's facts,
rendered blocks, one concept). Tables are HTML (`.brsr-wrap` CSS) for wrapping headers.

## Extending
- **New FY** (e.g. 2026-27): add the ranking to `universe.RANKINGS` (already there for 2026-27), run
  `python -m brsr.universe` (edit its FY list in `__main__`) and `python tools/build.py --fy 2026-27`.
  If NSE publishes a newer taxonomy, drop the zip into `taxonomy/`, run `python -m brsr.taxonomy`, check renders.
- **Display tweak for one table**: prefer a generic rule in `view._table`; `COL_AXES` order decides column axes.
- **Stage 2**: see § Stage 2 below.

## Verifying
```
python -c "import pandas as pd; from brsr import view; f=pd.read_parquet('data/facts_fy2025-26.parquet', filters=[('symbol','==','INFY')]); print(len(view.blocks(f,'2025-26','P6')[0]))"
streamlit run app.py --server.headless true   # then load pages with Playwright (node: require('playwright'))
```

## Stage 2: PDF verification (extract → verify → view)
1. **Extract** `python tools/extract.py --fy FY [--shard i/n] [--symbols ..] [--limit N] [--mode fast|accurate]`
   (`brsr/pdf.py`). Downloads `pdf_url` to `data/pdf/{fy}/` (gitignored), finds the BRSR pages, reads text/tables
   with PyMuPDF and Docling only on pages with unexplained facts → `data/pdfcells/{fy}/{SYMBOL}.parquet` (numeric
   cells + page, unit hints) and `_log*.csv`. Resumable and shardable. Deps: `requirements-extract.txt`
   (docling, pymupdf; install CPU torch first). **Not needed by the app.**
2. **Verify** `python tools/verify.py --fy FY [--symbols ..]` (`brsr/verify.py`, pure pandas) matches every numeric
   XBRL fact against that company's cells → `data/verified_fy{fy}.parquet`:
   `symbol, concept, dims (JSON), period (CY/PY/PPY), unit, xbrl_value, xbrl_num, pdf_value, pdf_raw, page, status, ratio, note`.
   Status: `MATCH` · `SCALE_ERROR` (PDF = XBRL × 10^3/5/6/7, `ratio` = xbrl/pdf) · `NOT_FOUND` · `AMBIGUOUS`
   (small/common numbers, several candidates; not confirmed) · `NO_PDF`. XBRL values are never changed.
3. **View** (`view.Company(facts, fy, ver)`): join key `(concept, dims json sorted, period)`. `Company.cell` appends a
   badge marker (`⟦M|p.N⟧` / `⟦S|..⟧` / `⟦N|⟧`) after the formatted value; `app.html_table` turns markers into
   `<span class="vb">` badges *after* HTML escaping (`view.badges_html`). ✓ MATCH (tooltip "PDF p.N"), ⚠ SCALE_ERROR
   ("PDF shows X (×ratio)"), ? NOT_FOUND, AMBIGUOUS nothing. Verified rows are read per company with parquet
   `filters` (`app.company_verified`); sidebar toggle "Show PDF check". Companies without rows show a caption.
   **Verification page**: per-company status counts (reads only symbol+status) and, for the selected company, a
   filterable SCALE_ERROR/NOT_FOUND table with `pdf_url#page=N` links.
