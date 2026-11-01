# Evidence-Based Stock Watchlist — Design Specification v2.1.1

**Date:** 2026-11-01  
**Status:** Approved for implementation (Phase 0 → G1 → offline MVP). No original backtest or live equity/option ranking is claimed, and no predictive validity is claimed.  
**Supersedes:** v2.1, which superseded the v2.0 design in the ChatGPT session handoff. The original Deep Research output and the v2.0 standalone spec are still not in this workspace; reconcile them if they are provided.  
**Authoritative companions:** `docs/DECISIONS.md` (one definition per topic; IDs such as DI-1 cited below), `docs/DATA_FEASIBILITY.md` (Phase 0 result). Where this spec and DECISIONS differ, **DECISIONS wins**. See the §10 changelog.

## 1. Objective and boundaries

Build a source-traceable, **research-priority** watchlist with three separate lanes:

1. **Core equities:** established U.S.-listed ordinary shares ranked using transparent, point-in-time quality, price momentum, and valuation features.
2. **Event-driven research:** pre-revenue, early-stage, regulatory or financing-dependent stocks tracked through a verified catalyst ledger and scenarios, not forced into an inappropriate profitability score.
3. **Cash-secured-put (CSP) suitability:** contracts assessed for willingness to own, liquidity, executable quote, full collateral, position concentration, and assignment downside. Options are **not** assumed to add alpha.

The product is **not** an automated execution agent, price-target generator, guarantee of alpha, or replacement for position-level judgment. An attractive quality score does not equal a trade approval.

**v2.1.1 release scope:**
- The core and event lanes are built in the offline MVP. Lane 3 (CSP) is **deferred** and its report section reads "not in this release".
- The data scope is free sources only (DATA_FEASIBILITY.md).
- Weekly cadence.
- Position sizing is a human decision at approval.

## 2. Phase 0: data feasibility is a blocking dependency

**No historical performance test can proceed** until there is a written data inventory for every required source, including coverage dates, permitted usage, identifiers, timestamp granularity, corporate actions, delistings, costs, and price.

| Dataset | Required for | Availability gate |
|---|---|---|
| Historical security master with listing and delisting histories, share class, exchange, industry, identifiers | Any survivorship-controlled equity backtest | **Required** |
| Daily adjusted total-return prices and contemporaneous raw prices, volumes, splits, dividends, delisting returns/exit behavior | Any equity ranking/backtest | **Required** |
| SEC filings and as-filed financial facts with filing acceptance/publication times, original values and any later restatements | Quality/valuation feature and backtest | **Required**, do not treat current XBRL response as an automatic PIT snapshot |
| Historical point-in-time **analyst consensus snapshots** with forecast-period identifiers and availability dates | Earnings **revision** feature | **Optional enhancement; if absent, disable entirely** |
| Historical bid/ask, changes to deliverables/multipliers and expiry calendars | Empirical CSP strategy testing | **Required only for CSP performance claims**; otherwise manual quote-time suitability only |
| Account equity, cash, other collateral and positions | Any trade-ready CSP evaluation | **Manual user-provided snapshot in MVP**; never inferred or accessed without consent |

**Decision `DATA_BASE`:** If PIT company facts, delisted historical universe and total-return prices are available, implement/test the baseline equity model. If any is missing, restrict the system to deterministic synthetic fixtures and *current descriptive research*, with `BACKTEST_BLOCKED_DATA`. Never substitute current constituent lists for historical membership.

**Decision `DATA_REVISIONS`:** Only if a properly licensed and sufficiently complete historical consensus dataset exists may the enhanced model be developed. A modern analyst estimate or latest SEC filing **cannot** reconstruct the analyst consensus investors saw historically. Free SEC EDGAR alone does not provide this signal.

**v2.1.1 Phase 0 result** (`docs/DATA_FEASIBILITY.md`):
- `DATA_BASE = BACKTEST_BLOCKED_DATA`: the free history window is 2 years, there are no free delisting returns, and there is no long-span as-of share-type history.
- `DATA_REVISIONS = DISABLED_NO_PIT_VENDOR`.
- The live weekly watcher is `LIVE_WATCHER_PENDING_SMOKE_TEST`.
- Free live sources: Massive Basic (grouped daily bars, ticker reference, splits, dividends, ticker overview), SEC submissions + companyfacts, SEC FSDS (history/reconciliation only), Ken French NYSE breakpoints, Alpha Vantage earnings calendar.
- Vendor errors are classified per DI-8 so that unavailable data is never confused with authorization, entitlement or history-window errors.

A data-feasibility report must list sources, license, historical span, `observed_at`, `available_at`, symbol mapping, delist coverage, corporate actions, source URLs and missingness. A **minimum 36 monthly observations in a never-used holdout** is required for a preliminary equity evaluation; aim for a materially longer development history and record the limitations of the minimum. No claim of robust predictability follows automatically from passing the minimum.

## 3. Explicit historical universe (the denominator)

**Base historical membership at month-end `t`:** securities whose **primary listing at t** was on NYSE, Nasdaq or NYSE American and whose security type at t was **ordinary common stock**, whether U.S. or foreign incorporated. Include companies subsequently delisted, acquired or bankrupt. Exclude ETFs, ETNs, CEFs, funds, preferred shares, warrants, rights, units, pre-merger SPAC shells and ADRs from the **initial core-ranking** universe. Record every exclusion reason; do not use today's membership as historical membership. Event-research may include excluded or newly listed names, separately labeled and unranked by the core model.

**v2.1.1 free-data implementation (UN-1, DI-5, DI-6):**
- "Ordinary common stock" = Massive ticker `type=CS`. The issuer must file 10-K/10-Q; 20-F/40-F filers are excluded with a reason, a documented deviation for foreign ordinary shares.
- Historical membership is reconstructed only from **archived** ticker-reference snapshots (gzip JSON + `retrieved_at`), because the vendor's `date` filter is effective-dated, not a record of what was known at the time. Backfills are labelled `EFFECTIVE_DATED_BACKFILL`.
- `security_id` is the share-class FIGI (with fallbacks); CIK is only the `issuer_id`. Ticker history is effective-dated.

**Size breakpoint denominator:** At each monthly rebalance, calculate the 20th percentile of capitalization among **NYSE-listed ordinary common shares in the base historical membership at t** with verified contemporaneous cap data; apply that **NYSE breakpoint** to every base-universe member across the three exchanges. The observed denominator, sample count, exclusions and market-cap missingness must be published for each rebalance. If market caps are not reconstructable at t, set `UNIVERSE_DATA_INCOMPLETE`; do not fabricate the percentile. This cutoff is a provisional microcap/capacity policy, not proven alpha.

**v2.1.1 (UN-2, UN-4):**
- The breakpoint is the **Ken French NYSE ME breakpoint** (CRSP share codes 10/11, excluding CEFs/REITs; $ millions × 1e6), using the latest month published at run time and archived with `retrieved_at`. Our own NYSE-denominator computation is a logged cross-check only.
- Market cap = Σ over share classes of verified class shares × class raw close. Class shares come from Massive ticker overview `share_class_shares_outstanding`, verified against the accession's Inline XBRL cover page; SEC companyfacts omits class-dimensioned facts.
- Unverified or incomplete class data is flagged (`MCAP_CLASS_SHARES_UNVERIFIED`, `MCAP_ESTIMATE_INCOMPLETE`). Vendor `market_cap` (weighted shares) is never used.

**Liquidity gate:** `ADV20_USD = mean(uncorrected close × shares traded over the last 20 completed sessions)` must be at least **$10 million**. Report corporate-action adjustments consistently. This threshold is an *engineering default subject to sensitivity analysis*, not a source of return points. Short listing histories or insufficient shares-traded observations receive `UNRATED_DATA` / event-only tracking, not a fabricated zero.

**v2.1.1 bar completeness (UN-5):**
- Each session's expected set is the archived base-universe snapshot. A missing bar defaults to `UNRESOLVED_MISSING_BAR`.
- `TRADING_HALT` or `NON_TRADING` requires an independent evidence record. `MISSING_SYMBOL` covers mapping failures; the vendor returns empty results for unknown symbols.
- Completeness = bars ÷ (expected − documented exclusions). Below 98% the run is `INCOMPLETE_DATA` and no new `TRADE_REVIEW` is emitted.

**Core scoring eligibility:** 252 historical trading sessions since listing, reliably adjusted price endpoints t−252 and t−21 sessions, at least 240 nonmissing price observations within that window, 20 valid close/volume sessions for ADV20, a valid as-of sector classification and data-coverage gates in §4. Model time is after close on the last trading day of each month; trades are assumed **no earlier than the next tradable session**. After-hours news enters no earlier than its first executable session. If observation time is only known as a date, apply a conservative one-trading-day availability lag.

**v2.1.1 (DI-1, UN-7):**
- SEC facts become available at the **next regular-session open strictly after `acceptanceDateTime`**, which is UTC and is converted to ET. `filingDate` is never availability.
- Session counts use an exchange calendar with holidays.

**Industry comparability:** Sector-relative percentiles require at least 20 eligible peer observations. If a peer set has fewer than 20, mark `UNRATED_PEER_GROUP` until a parent grouping is defined **before** testing. Banks, insurers, REITs and utilities use documented sector-specific quality/valuation adapters; until implemented they remain discoverable but `UNRATED_SECTOR_ADAPTER`, never silently compared using software-company ratios.

**v2.1.1 (UN-6):** with GICS licensed, the peer grouping is the **SIC code as of filing → Fama-French 12 industries**. Banks, insurers, REITs and utilities are identified by SIC range.

## 4. Explicit minimum data completeness

Every input record has `security_id`, `symbol_asof`, `source_uri`, `observed_at`, `available_at`, `value`, `unit`, and `quality_flag`. A filing period-end is **not** `available_at`. Revisions/restatements remain attached to distinct filing versions.

**v2.1.1 (DI-1 to DI-4, DI-7):**
- Facts are versioned per accession (`accn`). For each period, the latest accession with `available_at ≤ asof` wins.
- The FSDS `prevrpt` flag is **never read** by as-of logic: it is set retrospectively once a later amendment exists (verified on the posted 2010q1 file). Amendment status comes from dated submissions history.
- Live fundamentals use the SEC submissions + companyfacts APIs. Quarterly FSDS is for history and reconciliation only.
- Never use `frames` (last-filed values) or `fy` (the filing's fiscal year) for period identification.
- Human inputs (thesis/decision files) also carry `available_at` and are invisible to earlier runs.

### Baseline equity score — fixed block thresholds

- **Quality:** >=2 valid metrics out of 3, based on facts available as of t: gross profit / average assets, operating income / average assets, and cash from operations / average assets. Require complete trailing-12-month values and a strictly positive assets denominator. For a non-applicable industry, use its registered adapter; otherwise `UNRATED_SECTOR_ADAPTER`. If the last required financial disclosure was published >180 calendar days before t, flag `STALE_FINANCIALS` and do not rank in the quarterly-filer baseline.
- **Price momentum:** 12-to-1 month total-return momentum, `(adjusted_close[t−21] / adjusted_close[t−252]) − 1`, is **mandatory**. A 6-to-1-month momentum metric may be reported as context but never opportunistically substituted.
- **Valuation:** >=1 valid metric out of 2: earnings yield (TTM net income / as-of market cap) or free-cash-flow yield (TTM FCF / as-of market cap), market cap >0. Negative earnings/FCF yields are valid **unfavorable** inputs, not missing data. Any missing underlying fact is `UNKNOWN`, never zero.
- **Within-block method:** transform each valid metric into a peer-group percentile, orient higher-is-better, and average valid percentiles **only if its block minimum is met**. Do not reweight between blocks for missing data. Record coverage (quality 2/3 or 3/3; valuation 1/2 or 2/2), staleness, cohort and reasons. If *any* block minimum fails, output `UNRATED_DATA`, no composite score, but keep the company in a separate visible unranked section.
- **Baseline composite (pre-registered engineering hypothesis, NOT validated):** `0.40 × quality + 0.30 × 12-1 momentum + 0.30 × valuation`. Components 0–100. This is one **predeclared baseline** for evaluation; weights are not optimized by looking at holdout performance. **v2.1.1 (SC-1, SC-2):** the weights are printed as `PROVISIONAL` in every report, with a diagnostic sensitivity panel (equal, 50/25/25, 30/35/35: top-10 overlap, rank Spearman). Momentum uses our own total-return series (DECISIONS RT-1).

**Enhanced revision branch — off by default:** only with PIT consensus series and adequate cross-section coverage. Candidate formula: `0.35 quality + 0.30 valuation + 0.20 price momentum + 0.15 earnings revisions`. Each stock requires two comparable FY1 consensus observations at least 30 calendar days apart, mapped to an **unchanged fiscal target period**, plus >=2 contributing analysts in both snapshots, valid dates and source. A company's missing consensus is `UNRATED_REVISION` in the *enhanced branch* but it remains eligible for the baseline. Never silently rescale enhanced model weights.

### Overlap check happens during feature development, **before scoring approval**

Task 3 must generate a **training-fold-only** diagnostic covering at least 24 monthly cross-sections (when accessible) and at least 100 covered stocks per monthly comparison: Spearman correlation of price-momentum vs revision ranks, and correlation among profitability/revision metrics; a training-only incremental rank information-coefficient analysis; coverage by sector, capitalization and time. Do not peek at the final holdout for signal choice.

**Default decision:** if the absolute median price/revision Spearman rho is >=0.70, or PIT revision observations are available for <80% of the otherwise eligible research cohort, the enhanced combination is `BLOCKED_OVERLAP_OR_COVERAGE` pending a separately documented model amendment. Even if both tests pass, the enhanced candidate must demonstrate incremental value **within training folds** to qualify as a pre-registered challenger for final testing. Correlation alone does not prove or disprove incremental forecasting power. The original 30/30/20/20 model is relegated to the historical v2.0 design and is not used operationally.

## 5. Event-driven lane

Maintain company/agency filing link, publication timestamp, event status (`CONFIRMED`, `EXPECTED`, `UNCONFIRMED`), decision authority, required permits/contracts, financing/runway, dilution risks, management statements, expectations, and bull/base/bear outcomes. Probabilities are explicitly subjective. New listings and pre-revenue companies may be `RESEARCH`/`MONITOR` without a quality rank. A calendar event is never automatic bullish alpha. Dates without primary proof remain `UNCONFIRMED`.

## 6. CSP suitability and manually supplied account inputs

> **v2.1.1: deferred.** This section is retained as the reference design for a later release; it is not implemented in the offline MVP.

Input schema requires `account_id` (user-selected nickname), `snapshot_asof`, `net_liquidation_value_usd`, `available_cash_usd`, `committed_put_collateral_usd`, `positions`, `theme_exposures` and explicit author approval of freshness. No automated account retrieval, guessing brokerage balances, or transfers between accounts. Refresh before any trading session used for quote-based decisions; otherwise flag `ACCOUNT_SNAPSHOT_STALE` and do not escalate to `TRADE_REVIEW`.

**Contract gate:** Confirm `underlying_id`, strike, expiry, exact deliverable and multiplier, bid, ask, quote timestamp, options liquidity, corporate-action adjustments, earnings/catalysts before expiry, willingness to own, and brokerage approval status (manually checked). Full collateral = `strike × actual deliverable share count × number of contracts` for a standard share-settled put; **complex adjusted deliverables require explicit contract-specific cash/share payoff calculation**, not an assumed 100-share rule. Existing open puts' committed collateral must be reserved first. Do not claim midpoint execution.

**Conservative *provisional* risk policy:** Full assignment value for any new single name <=15% of that account's manually supplied net liquidation value; new correlated theme exposure <=30% (across all accounts on a consolidated view); total simultaneous-assignment collateral <= available account cash net of already committed reserves, while retaining a configurable cash buffer. These are policy defaults, *not empirically optimized* or universal advice. If one 100-share $50 strike contract requires $5,000, the 15% cap implies account NLV >=$33,333.34; a smaller account is `INELIGIBLE_ACCOUNT_SIZE` for this particular contract. Never relax the cap invisibly; any change requires a new, logged version/explicit approval. A contract that cannot fit is a valid **no-trade** result.

For an eligible, manually quoted put, report obligation, estimated credit using an executable-side conservative fill assumption, breakeven, maximum gain, down-to-zero terminal risk, -20/-40/-60% scenarios, event flags, bid/ask spread, DTE, premium vs collateral and simultaneous assignment stress. Covered calls after assignment are a distinct decision, not a guaranteed remedy.

## 7. States, flags and report summaries (separate types)

**One and only one per-candidate `state`** (v2.1.1, DECISIONS WF-1; evaluated in this precedence order, first match wins):

1. `INELIGIBLE`: historical universe, liquidity, instrument or explicit risk-cap hard gate failed; `reason_codes` required.
2. `UNRATED_DATA`: required scoring data, peer adapter, security mapping or reliable timestamps absent; company remains visible (any thesis is kept on file).
3. `REJECTED`: the current thesis records a human rejection or falsification; record why.
4. `TRADE_REVIEW`: complete thesis, **and** its entry condition is met at the as-of close, **and** the hard gates pass (fresh data, complete run, no earnings within 5 sessions, no `INVALIDATION_HIT`, rank ≤ 30). **Awaiting human approval.** Never place an order automatically.
5. `MONITOR`: thesis, counter-thesis, entry condition, invalidation and next review are recorded; trigger not satisfied.
6. `RESEARCH`: a draft thesis exists; the setup is incomplete.
7. `RANKED` (*new in v2.1.1*): core-scored with full coverage, no thesis on file.

**Signals are independent of state** (WF-2):
- `TOP10_PERSISTENCE` (top-10 in two consecutive weekly runs) is computed for every rated security and always logged, even when a thesis exists. **It triggers research review, not a buy.**
- `RESEARCH_REVIEW_DUE` is only a display flag shown when no thesis exists.
- Review reasons (`REVIEW_DUE:<reason>`) are listed in DECISIONS WF-2.
- Human approval is a timestamped DecisionLog event, not a state.

`risk_flags` is a separate array (`EARNINGS_WITHIN_DTE`, `BINARY_EVENT`, `ACCOUNT_INPUT_REQUIRED`, `STALE_QUOTE`, `CONCENTRATION_BREACH`, etc.). A flag that fails a hard gate blocks `TRADE_REVIEW`; informational flags do not become competing states. `REVIEW_REQUIRED` and `SETUP_READY` are removed from the state vocabulary. `INELIGIBLE_ACCOUNT_SIZE` is a reason code, not a state.

**Report-level `summary_state`:** `HAS_TRADE_REVIEW_CANDIDATES` or `NO_TRADE_REVIEW_CANDIDATES`, derived from the three lanes. The latter is not a per-stock status and does **not** mean there are no research-worthy candidates. All `TRADE_REVIEW` securities still need fresh quotes and human judgment before trading.

## 8. Success measurement

> **v2.1.1 change (DECISIONS EV-1 to EV-3, §8):**
> - The net OOS information ratio defined below is now a **future research objective**, not a release or approval condition. It can only be evaluated once the historical-backtest data gate passes, which is blocked on free data. Even then it is reported with uncertainty (CI, false-pass probability ≈ 33% at 36 months for true IR = 0) and sensitivity, never as a single-threshold verdict.
> - Releases are gated by **operational acceptance criteria** (DECISIONS §8).
> - Forward monitoring keeps a DecisionLog with four separately reported streams: ranking quality (rank IC, Spearman), `TOP10_PERSISTENCE`, signal-based `TRADE_REVIEW`, and approval-based entries.
> - Entries use the DECISIONS EN-2 fill model: primary = executable at the next open; intraday limit trade-through and intraday stop triggers are sensitivity only; `ENTRY_NOT_FILLED` and `ENTRY_NOT_TRIGGERED` are logged.
> - Returns follow RT-1: no dividend on the entry day; the dividend is included on an ex-date exit.
> - Outcomes stay `PENDING_OUTCOME` until the horizon (126 sessions primary) has elapsed. Delisting outcomes without confirmed proceeds are unresolved or approximate and excluded from primary aggregates.
> - Confidence intervals cluster by entry-week cohort and use a moving-block bootstrap with block ≥ horizon. Below an effective sample of 30, the report says `INSUFFICIENT_SAMPLE` and shows no CI.

### 8.1 Future research objective (historical, blocked on free data)

**Fixed evaluation portfolio:** top 50 core-model eligible names by score at each month-end, equally weighted, rebalanced at next tradable session, long-only, dividends reinvested, cash drag and unfillable trades handled explicitly; no leverage. If fewer than 50 rankable names exist in a test month, flag the month/data period as invalid rather than silently changing the portfolio design. Cash flows and all fees/slippage must use a frozen cost schedule specified in `config/research.yml` **before** the holdout is evaluated.

**Benchmark:** SPY total return (adjusted for distributions, ETF expenses already reflected in fund NAV/price). This is a practical investable proxy, not identical to a theoretical S&P 500 index series.

**Primary metric and formula:** OOS **annualized information ratio** relative to SPY, net all modeled costs: `sqrt(12) × mean(monthly portfolio return − monthly SPY return) / stddev(monthly active return)`. If tracking-error standard deviation is zero or insufficient data, mark `UNDEFINED_METRIC`.

**Pre-registered provisional promotion condition:** `OOS IR > 0.25` on at least **36 untouched monthly observations** with no integrity failures. This value is a policy hurdle selected before testing, not an academically proven cutoff, and 36 months cannot prove persistence. Report confidence intervals and robustness **as diagnostics, not additional model-selection targets**. A pass authorizes *prospective paper monitoring only*, not real trading.

All other metrics—CAGR, drawdown, Sharpe, hit rate, turnover, tail risk, factor attribution, rank IC, contribution and sensitivity—are **secondary diagnostics**; do not select variants by cherry-picking secondary metrics. A separate options strategy performance study (if pursued) must independently pre-register its own **single** primary objective and suitable cash/collateral benchmark *before* seeing options test outcomes. In v2.1, CSP is a suitability and risk module, not a backtested alpha strategy.

**Split/controls:** training-only feature analysis and design freezes, expanding/rolling walk-forward development, then a final never-touched >=36-month holdout. Predeclare calendar split after confirming data range, before inspecting any forward returns or scores. Compare baseline to SPY, sector-neutral and unranked equal-weight universe as explanatory references. Choose and freeze **one champion model** (baseline by default, or the enhanced variant only if selected using training data and documented before holdout access). Evaluate only this champion against the primary promotion hurdle on the final holdout. An optional comparison with the other predeclared formulation is **descriptive only**; choosing the better one after seeing holdout returns would require a new, independent prospective holdout. Any decisions based on holdout results force a new version and an independent future holdout.

## 9. Traceability and acceptance

Each ranked row records `model_version`, `asof`, `security_id`, `symbol_asof`, `universe_inclusion`, `source_ids` (exact URLs/accessions), data coverage, block scores, sector cohort, rank, verified catalyst and status, bull/bear thesis, entry trigger, invalidation, missingness, account-risk fit, and next review. All source claims must map to a line in `docs/SOURCES.md`; do not mislabel SEC as OpenAI or cite an NBER homepage as proof of a specific study.

**Acceptance gates:**

1. Phase 0 reports data source rights/coverage and blocks unsupported tests.
2. Cohorts at historical dates include then-listed companies that later delisted; denom and exclusions reconstructable.
3. Unit tests reproduce block coverage, missingness, source freshness and no-lookahead.
4. Correlation/incremental checks occur during feature development, training-only, before enhanced weights are applied.
5. Account data are manual and stale input blocks CSP `TRADE_REVIEW`; adjusted contracts never default to 100 shares.
6. Candidate states and report state are separate typed fields.
7. ~~Only net OOS information ratio evaluates core-model promotion~~ (v2.1.1: IR is a future research objective; releases use the operational criteria in DECISIONS §8). No simulated output is portrayed as empirical performance.
8. *(v2.1.1)* Vendor errors are classified (DI-8), credentials are never logged or committed (DI-9), and vendor data stays out of git.

See `docs/superpowers/plans/2026-11-01-stockwatch-v2.1.1.md` for the current test-first implementation plan (supersedes `docs/PLAN.md`) and `docs/SOURCES.md` for individually verifiable references.

## 10. Changelog

**v2.1.1 (2026-11-01).** Built from the Claude review rounds and the user's corrections; verified against primary sources (DATA_FEASIBILITY.md).
- Phase 0 result: free path. Backtest blocked, revisions disabled, live watcher pending the smoke test.
- SEC as-of by accession + acceptance time (UTC→ET, next open). `prevrpt` banned. Live vs history SEC feeds separated.
- Archived, effective-dated vendor metadata. Share-class identity (FIGI). Verified multi-class market cap.
- French NYSE breakpoint. SIC→FF12 peers. Bar-completeness taxonomy with `UNRESOLVED_MISSING_BAR`. Vendor error taxonomy.
- New `RANKED` state. State-independent `TOP10_PERSISTENCE` signal. Timestamped human inputs and approvals.
- Explicit hypothetical fill model (limit, stop, immediate) with `ENTRY_NOT_FILLED` and `ENTRY_NOT_TRIGGERED`. Dividend timing. Delisting outcomes unresolved or approximate.
- IR demoted to a future research objective. Dependence-aware statistics with `INSUFFICIENT_SAMPLE`. Operational release criteria.
- CSP lane deferred.

**v2.1 (2026-11-01).** ChatGPT revision addressing the eight v2.0 gaps (ISSUE_RESOLUTIONS.md).
