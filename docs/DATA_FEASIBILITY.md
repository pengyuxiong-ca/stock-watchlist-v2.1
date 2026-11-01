# Phase 0 — Data Feasibility Report (Stockwatch v2.1.1)

**Retrieved / verified:** 2026-11-01. Pages were fetched by web-research agents; anything not seen on a fetched page is marked **UNVERIFIED**.
**Scope:** free data only. No commercial license is assumed or required for the live watcher.
**Status of this document:** desk research. Endpoint behaviour for keyed APIs is **DOCUMENTED** but still needs the authenticated smoke test (`docs/SMOKE_TEST_<date>.md`).

## 1. Verdicts

| Gate | Verdict | Reason |
|---|---|---|
| `DATA_BASE` (historical backtest) | **`BACKTEST_BLOCKED_DATA`** | Free bar/reference history is 2 years (Massive Basic). There are no free delisting returns and no long-span as-of share-type history |
| `DATA_REVISIONS` | **`DISABLED_NO_PIT_VENDOR`** | Point-in-time consensus (I/B/E/S, Zacks, FactSet) is institutional/quote-only |
| Live weekly watcher (current descriptive mode) | **`LIVE_WATCHER_PENDING_SMOKE_TEST`** | Every required live input has a documented free source (§2); entitlement, pagination, completeness and rate limits still have to be confirmed with a real key |

## 2. Dataset inventory (free path)

| # | Dataset | Source | URL | License / limits | History | PIT quality | Status |
|---|---|---|---|---|---|---|---|
| D1 | Security master: as-of tickers, type, FIGI, CIK, delisting | Massive Basic `GET /v3/reference/tickers` (`date`, `type`, `active` default true, `limit` ≤ 1000, cursor `next_url`; fields `composite_figi`, `share_class_figi`, `cik`, `delisted_utc`, `primary_exchange`) | https://massive.com/docs/rest/stocks/tickers/all-tickers | Basic $0, personal license, 5 calls/min | 2 years (all history from 2003-09-10 is paid) | **Effective-dated**, not "known at the time", so we archive responses going forward | DOCUMENTED → smoke test |
| D1b | Ticker type codes | `GET /v3/reference/tickers/types`; enum CS, ADRC, ADRP, ADRR, UNIT, RIGHT, PFD, FUND, SP, WARRANT, INDEX, ETF, ETN, OS, GDR, OTHER, NYRS, AGEN, EQLK, BOND, ADRW, BASKET, LT | https://massive.com/docs/rest/stocks/tickers/ticker-types | as above | — | Only CS has a documented description; the others are resolved at runtime | DOCUMENTED → smoke test |
| D1c | Delisting events, former names | EDGAR submissions `formerNames` (dated); Form 25 / 25-NSE via full-text search (2001+) and form indexes (1994Q3+) | https://www.sec.gov/search-filings/edgar-application-programming-interfaces ; https://www.sec.gov/edgar/search/efts-faq.html | Free; 10 req/s; declared User-Agent | 1994+ | Event dates only | FREE_PARTIAL |
| D2a | Daily bars, full market | Massive Basic `GET /v2/aggs/grouped/locale/us/market/stocks/{date}` (`adjusted` = splits only; fields `T,o,h,l,c,v,vw,n,t`) | https://massive.com/docs/rest/stocks/aggregates/daily-market-summary | Basic; **available after midnight ET, HTTP 403 before** | 2 years | Raw (`adjusted=false`) is archived; total return computed by us | DOCUMENTED → smoke test |
| D2a-kb | Basic availability timing | Massive knowledge base | https://massive.com/knowledge-base/article/on-the-free-basic-plan-when-can-i-pull-the-previous-trading-days-data | — | — | — | DOCUMENTED |
| D2b | Splits | Massive `GET /stocks/v1/splits` (`execution_date`, `split_from` = old shares, `split_to` = new shares, `adjustment_type`, `historical_adjustment_factor`; limit ≤ 5000). `/v3/reference/splits` is **deprecated** | https://massive.com/docs/rest/stocks/corporate-actions/splits | Basic, EOD | 2 years | Event-dated | DOCUMENTED → smoke test |
| D2c | Dividends | Massive `GET /stocks/v1/dividends` (`ex_dividend_date`, `cash_amount`, `pay_date`, `distribution_type`, `historical_adjustment_factor`, `split_adjusted_cash_amount`; limit ≤ 5000) | https://massive.com/docs/rest/stocks/corporate-actions/dividends | Basic, EOD | 2 years | Ex-date taken from data (specials ≥ 25% have different ex-date rules) | DOCUMENTED → smoke test |
| D2d | Delisting returns | none free (CRSP: "delivered to licensees") | https://indexes.morningstar.com/research-data-products/crsp-us-stock-databases | — | — | — | **NOT_FREE** |
| D3 | As-filed fundamentals, live | EDGAR submissions (`acceptanceDateTime` in **UTC**, `filingDate`, `form`, `accessionNumber`) + companyfacts (`accn`, `filed`, `form`, `fy`, `fp`, `start`, `end`, `val`) | https://data.sec.gov/submissions/CIK0000320193.json ; https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json | Free; submissions update <1 s, XBRL APIs <1 min | XBRL from 2009 (large) / **2011 (all filers)** | Accession-level versioning possible. **Do not use `frames`** (last-filed) **or `fy`** (the filing's fiscal year) for as-of logic | FREE_OK |
| D3b | As-filed fundamentals, history / reconciliation | SEC Financial Statement Data Sets (`sub.accepted`, values "as filed"); quarterly, ~1–2 weeks lag, submissions from 2009-04-15; since Dec 2024 primary statements only; files are re-posted | https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets ; https://www.sec.gov/files/financial-statement-data-sets.pdf | Free | 2009Q2+ | **`prevrpt` is retrospective** (see §3) | FREE_OK (history only) |
| D4 | PIT analyst consensus | none free | https://www.lseg.com/en/data-catalogue/company-data/ibes-estimates/broker-estimates | Institutional | — | — | **NOT_FREE** |
| D5 | Industry as of filing | FSDS `sub.sic` ("assigned by the SEC as of the filing date") → Ken French FF12 definitions | https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html (`Siccodes12.zip`; exact file URL to be confirmed in the smoke test) | Free | 2009+ | Filing-dated | FREE_PARTIAL (GICS is licensed) |
| D6 | NYSE size breakpoints | Ken French `ME_Breakpoints`: NYSE stocks with CRSP share code 10/11, **excluding CEFs and REITs**, every 5th percentile, $ millions; Dec 1925 → Sep 2026; rebuilt monthly (~1-month lag) | https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_me_breakpoints.html | Free download | 1925+ | Archived with `retrieved_at`; latest published month used at run time | FREE_OK |
| D7 | Earnings calendar | Alpha Vantage `EARNINGS_CALENDAR` without `symbol` returns **all companies**, CSV, horizon 3/6/12 months; free key 25 req/day | https://www.alphavantage.co/documentation/ | Personal, non-commercial (search summary of ToS PDF; **ToS text UNVERIFIED**) | Forward only | Not reconstructable historically | FREE_PARTIAL (live only) |
| D8 | SPY total return | Massive bars + dividends → our return engine | https://massive.com/docs/rest/stocks/aggregates/daily-market-summary ; https://massive.com/docs/rest/stocks/corporate-actions/dividends | as above | 2 years | — | DOCUMENTED → smoke test |
| D9 | Class-level shares | Massive `GET /v3/reference/tickers/{ticker}` `share_class_shares_outstanding` (point-in-time via `date`, matched to SEC period of report), **verified against** the accession's Inline XBRL cover page (EFM Vol II §6.5.26 `StatementClassOfStockAxis`). Massive `market_cap` uses weighted shares, so it is **never used** | https://massive.com/docs/rest/stocks/tickers/ticker-overview ; https://www.sec.gov/info/edgar/specifications/edgarfm-vol2-v55.pdf | Basic; 1 call per ticker | 2 years | companyfacts **omits dimensional facts** (Alphabet has no `dei:EntityCommonStockSharesOutstanding`) | FREE_PARTIAL |

## 3. Evidence for decisive findings

| Finding | Evidence |
|---|---|
| `prevrpt` leaks future information | Readme: "prevrpt – Previous Report –TRUE indicates that the submission information was subsequently amended". Test: in the currently posted 2010q1.zip (Last-Modified 2024-12-27), DIRECTV's 10-K filed 2010-02-26 has prevrpt=1 while its 10-K/A was filed 2010-08-10 (CIK 0001465112 submissions) |
| Acceptance time is UTC | Apple 10-K `acceptanceDateTime` 2025-10-31T10:01:26.000Z vs EDGAR header 20251031060126 (ET) |
| Filing-date rule | 17 CFR 232.13(a)(2): direct transmission **commencing** after 5:30 p.m. ET is deemed filed the next business day. EDGAR hours 6 a.m.–10 p.m. ET (https://www.sec.gov/os/accessing-edgar-data) |
| XBRL APIs omit dimensional facts | API page: facts that "(1) Use a non-custom taxonomy… (2) Apply to the entire filing entity" |
| Cover-page tagging | Release 33-10618 (https://www.sec.gov/rules/final/2019/33-10618.pdf): all cover-page data tagged, compliance phased in for periods ending on/after 2019-06-15 / 2020-06-15 / 2021-06-15 |
| XBRL phase-in | Release 33-9002 (https://www.sec.gov/rules/final/2009/33-9002.pdf): June 15, 2009 / 2010 / 2011 |
| Massive Basic plan | https://massive.com/pricing plan JSON: "5 API Calls / Minute", "2 Years Historical Data", "End of Day Data", `license_type: personal` |
| Grouped daily timing | KB: "a trading day's bars are available after midnight ET… before then a request for that day returns HTTP 403" |
| Unknown symbol is silent | KB (https://massive.com/knowledge-base/article/why-are-ticker-symbols-with-dashes-not-showing-in-massives-system): dot share classes (BRK.B), lowercase `p` preferreds; "an unknown symbol returns an empty result rather than an error" |

## 4. Rate budget (Massive Basic, 5 calls/min)

| Job | Calls | Time |
|---|---|---|
| Weekly run (5 grouped-daily + ~12 ticker pages + 2–4 corporate-action pages) | ≈ 20 | ≈ 4 min |
| One-time 2-year bar backfill | ≈ 502 | ≈ 1.7 h |
| Ticker overview (class shares), multi-class issuers + names within ±20% of P20 only, monthly | tens to low hundreds | < 1 h |
| Full overview pass (avoided) | ≈ 5,000 | ≈ 17 h |

## 5. Which v2.1 acceptance gates cannot be met on the free path

| SPEC §9 gate | Free path |
|---|---|
| 1 Phase 0 data rights/coverage, blocks unsupported tests | **PASS** (this report + `phase0.py` gate) |
| 2 Historical cohorts include later-delisted names; denominator reconstructable | **BLOCKED historically** (2-year window); PASS prospectively via archived snapshots + French breakpoints |
| 3 Unit tests for coverage, missingness, freshness, no look-ahead | PASS (offline MVP) |
| 4 Overlap checks before enhanced weights | **N/A**: revisions disabled |
| 5 Manual account data, adjusted contracts | N/A in this release (CSP deferred) |
| 6 Separate state/report types | PASS (offline MVP) |
| 7 Net OOS IR evaluates promotion | **BLOCKED**; IR is a future research objective (DECISIONS: Research objective) |

## 6. Sources indispensable for genuine historical validation (why the backtest stays blocked)
1. A survivorship-free security master with share-type history.
2. Total-return prices including delisted names.
3. **Delisting returns** (CRSP only).
4. As-filed fundamentals with acceptance time (free from 2011 via EDGAR).
5. NYSE breakpoints (free).
6. A multi-year span (252-session warm-up + development + holdout).

Only 4 and 5 are met for free over a long span.

**Commercial reference (not a prerequisite; scope stays free-only):** Sharadar's personal bundle price was seen once on sharadar.com/subscribe by a research agent and is **UNCONFIRMED** until verified directly. CRSP/Compustat/I/B/E/S via WRDS are "academic and non-commercial research only".

## 7. UNVERIFIED items (to be resolved by the smoke test or left flagged)
- Alpha Vantage ToS text (PDF not extractable).
- What Massive `o` (open) represents (first trade vs auction print).
- Whether Basic serves `date`-filtered tickers older than 2 years (expected `HISTORY_WINDOW_EXCEEDED`).
- Ken French column 2 = firm count (inferred from values).
- Halt-evidence source for `TRADING_HALT` classification (none confirmed free).
- SSRN 2961979 and the S&P Global PIT page (HTTP 403).
