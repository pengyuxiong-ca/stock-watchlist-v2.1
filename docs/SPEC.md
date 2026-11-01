# Evidence-Based Stock Watchlist — Design Specification v2.1

**Date:** 2026-11-01  
**Status:** Proposed, source-checked methodology. No implementation, original backtest, or live equity/option ranking is claimed.  
**Supersedes:** v2.0 design described in the ChatGPT session handoff. The original full Deep Research output and v2.0 standalone spec were not available in this artifact workspace; reconcile them if subsequently provided.

## 1. Objective and boundaries

Build a source-traceable, **research-priority** watchlist with three separate lanes:

1. **Core equities:** established U.S.-listed ordinary shares ranked using transparent, point-in-time quality, price momentum, and valuation features.
2. **Event-driven research:** pre-revenue, early-stage, regulatory or financing-dependent stocks tracked through a verified catalyst ledger and scenarios, not forced into an inappropriate profitability score.
3. **Cash-secured-put (CSP) suitability:** contracts assessed for willingness to own, liquidity, executable quote, full collateral, position concentration, and assignment downside. Options are **not** assumed to add alpha.

The product is **not** an automated execution agent, price-target generator, guarantee of alpha, or replacement for position-level judgment. An attractive quality score does not equal a trade approval.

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

A data-feasibility report must list sources, license, historical span, `observed_at`, `available_at`, symbol mapping, delist coverage, corporate actions, source URLs and missingness. A **minimum 36 monthly observations in a never-used holdout** is required for a preliminary equity evaluation; aim for a materially longer development history and record the limitations of the minimum. No claim of robust predictability follows automatically from passing the minimum.

## 3. Explicit historical universe (the denominator)

**Base historical membership at month-end `t`:** securities whose **primary listing at t** was on NYSE, Nasdaq or NYSE American and whose security type at t was **ordinary common stock**, whether U.S. or foreign incorporated. Include companies subsequently delisted, acquired or bankrupt. Exclude ETFs, ETNs, CEFs, funds, preferred shares, warrants, rights, units, pre-merger SPAC shells and ADRs from the **initial core-ranking** universe. Record every exclusion reason; do not use today's membership as historical membership. Event-research may include excluded or newly listed names, separately labeled and unranked by the core model.

**Size breakpoint denominator:** At each monthly rebalance, calculate the 20th percentile of capitalization among **NYSE-listed ordinary common shares in the base historical membership at t** with verified contemporaneous cap data; apply that **NYSE breakpoint** to every base-universe member across the three exchanges. The observed denominator, sample count, exclusions and market-cap missingness must be published for each rebalance. If market caps are not reconstructable at t, set `UNIVERSE_DATA_INCOMPLETE`; do not fabricate the percentile. This cutoff is a provisional microcap/capacity policy, not proven alpha.

**Liquidity gate:** `ADV20_USD = mean(uncorrected close × shares traded over the last 20 completed sessions)` must be at least **$10 million**. Report corporate-action adjustments consistently. This threshold is an *engineering default subject to sensitivity analysis*, not a source of return points. Short listing histories or insufficient shares-traded observations receive `UNRATED_DATA` / event-only tracking, not a fabricated zero.

**Core scoring eligibility:** 252 historical trading sessions since listing, reliably adjusted price endpoints t−252 and t−21 sessions, at least 240 nonmissing price observations within that window, 20 valid close/volume sessions for ADV20, a valid as-of sector classification and data-coverage gates in §4. Model time is after close on the last trading day of each month; trades are assumed **no earlier than the next tradable session**. After-hours news enters no earlier than its first executable session. If observation time is only known as a date, apply a conservative one-trading-day availability lag.

**Industry comparability:** Sector-relative percentiles require at least 20 eligible peer observations. If a peer set has fewer than 20, mark `UNRATED_PEER_GROUP` until a parent grouping is defined **before** testing. Banks, insurers, REITs and utilities use documented sector-specific quality/valuation adapters; until implemented they remain discoverable but `UNRATED_SECTOR_ADAPTER`, never silently compared using software-company ratios.

## 4. Explicit minimum data completeness

Every input record has `security_id`, `symbol_asof`, `source_uri`, `observed_at`, `available_at`, `value`, `unit`, and `quality_flag`. A filing period-end is **not** `available_at`. Revisions/restatements remain attached to distinct filing versions.

### Baseline equity score — fixed block thresholds

- **Quality:** >=2 valid metrics out of 3, based on facts available as of t: gross profit / average assets, operating income / average assets, and cash from operations / average assets. Require complete trailing-12-month values and a strictly positive assets denominator. For a non-applicable industry, use its registered adapter; otherwise `UNRATED_SECTOR_ADAPTER`. If the last required financial disclosure was published >180 calendar days before t, flag `STALE_FINANCIALS` and do not rank in the quarterly-filer baseline.
- **Price momentum:** 12-to-1 month total-return momentum, `(adjusted_close[t−21] / adjusted_close[t−252]) − 1`, is **mandatory**. A 6-to-1-month momentum metric may be reported as context but never opportunistically substituted.
- **Valuation:** >=1 valid metric out of 2: earnings yield (TTM net income / as-of market cap) or free-cash-flow yield (TTM FCF / as-of market cap), market cap >0. Negative earnings/FCF yields are valid **unfavorable** inputs, not missing data. Any missing underlying fact is `UNKNOWN`, never zero.
- **Within-block method:** transform each valid metric into a peer-group percentile, orient higher-is-better, and average valid percentiles **only if its block minimum is met**. Do not reweight between blocks for missing data. Record coverage (quality 2/3 or 3/3; valuation 1/2 or 2/2), staleness, cohort and reasons. If *any* block minimum fails, output `UNRATED_DATA`, no composite score, but keep the company in a separate visible unranked section.
- **Baseline composite (pre-registered engineering hypothesis, NOT validated):** `0.40 × quality + 0.30 × 12-1 momentum + 0.30 × valuation`. Components 0–100. This is one **predeclared baseline** for evaluation; weights are not optimized by looking at holdout performance.

**Enhanced revision branch — off by default:** only with PIT consensus series and adequate cross-section coverage. Candidate formula: `0.35 quality + 0.30 valuation + 0.20 price momentum + 0.15 earnings revisions`. Each stock requires two comparable FY1 consensus observations at least 30 calendar days apart, mapped to an **unchanged fiscal target period**, plus >=2 contributing analysts in both snapshots, valid dates and source. A company's missing consensus is `UNRATED_REVISION` in the *enhanced branch* but it remains eligible for the baseline. Never silently rescale enhanced model weights.

### Overlap check happens during feature development, **before scoring approval**

Task 3 must generate a **training-fold-only** diagnostic covering at least 24 monthly cross-sections (when accessible) and at least 100 covered stocks per monthly comparison: Spearman correlation of price-momentum vs revision ranks, and correlation among profitability/revision metrics; a training-only incremental rank information-coefficient analysis; coverage by sector, capitalization and time. Do not peek at the final holdout for signal choice.

**Default decision:** if the absolute median price/revision Spearman rho is >=0.70, or PIT revision observations are available for <80% of the otherwise eligible research cohort, the enhanced combination is `BLOCKED_OVERLAP_OR_COVERAGE` pending a separately documented model amendment. Even if both tests pass, the enhanced candidate must demonstrate incremental value **within training folds** to qualify as a pre-registered challenger for final testing. Correlation alone does not prove or disprove incremental forecasting power. The original 30/30/20/20 model is relegated to the historical v2.0 design and is not used operationally.

## 5. Event-driven lane

Maintain company/agency filing link, publication timestamp, event status (`CONFIRMED`, `EXPECTED`, `UNCONFIRMED`), decision authority, required permits/contracts, financing/runway, dilution risks, management statements, expectations, and bull/base/bear outcomes. Probabilities are explicitly subjective. New listings and pre-revenue companies may be `RESEARCH`/`MONITOR` without a quality rank. A calendar event is never automatic bullish alpha. Dates without primary proof remain `UNCONFIRMED`.

## 6. CSP suitability and manually supplied account inputs

Input schema requires `account_id` (user-selected nickname), `snapshot_asof`, `net_liquidation_value_usd`, `available_cash_usd`, `committed_put_collateral_usd`, `positions`, `theme_exposures` and explicit author approval of freshness. No automated account retrieval, guessing brokerage balances, or transfers between accounts. Refresh before any trading session used for quote-based decisions; otherwise flag `ACCOUNT_SNAPSHOT_STALE` and do not escalate to `TRADE_REVIEW`.

**Contract gate:** Confirm `underlying_id`, strike, expiry, exact deliverable and multiplier, bid, ask, quote timestamp, options liquidity, corporate-action adjustments, earnings/catalysts before expiry, willingness to own, and brokerage approval status (manually checked). Full collateral = `strike × actual deliverable share count × number of contracts` for a standard share-settled put; **complex adjusted deliverables require explicit contract-specific cash/share payoff calculation**, not an assumed 100-share rule. Existing open puts' committed collateral must be reserved first. Do not claim midpoint execution.

**Conservative *provisional* risk policy:** Full assignment value for any new single name <=15% of that account's manually supplied net liquidation value; new correlated theme exposure <=30% (across all accounts on a consolidated view); total simultaneous-assignment collateral <= available account cash net of already committed reserves, while retaining a configurable cash buffer. These are policy defaults, *not empirically optimized* or universal advice. If one 100-share $50 strike contract requires $5,000, the 15% cap implies account NLV >=$33,333.34; a smaller account is `INELIGIBLE_ACCOUNT_SIZE` for this particular contract. Never relax the cap invisibly; any change requires a new, logged version/explicit approval. A contract that cannot fit is a valid **no-trade** result.

For an eligible, manually quoted put, report obligation, estimated credit using an executable-side conservative fill assumption, breakeven, maximum gain, down-to-zero terminal risk, -20/-40/-60% scenarios, event flags, bid/ask spread, DTE, premium vs collateral and simultaneous assignment stress. Covered calls after assignment are a distinct decision, not a guaranteed remedy.

## 7. States, flags and report summaries (separate types)

**One and only one per-candidate `state`:**

- `INELIGIBLE`: historical universe, liquidity, instrument or explicit risk-cap hard gate failed; `reason_codes` required.
- `UNRATED_DATA`: required scoring data, peer adapter, security mapping or reliable timestamps absent; company remains visible.
- `RESEARCH`: source-reviewed thesis exists, but setup is incomplete and there is no specific watch condition yet.
- `MONITOR`: thesis, counter-thesis, next verified check and explicit trigger/invalidation conditions are recorded; trigger not satisfied.
- `TRADE_REVIEW`: all objective data, event, account and risk gates pass and a predefined trigger is met; **awaiting human approval**. Never place an order automatically.
- `REJECTED`: human rejected or thesis has been falsified; record why.

`risk_flags` is a separate array (`EARNINGS_WITHIN_DTE`, `BINARY_EVENT`, `ACCOUNT_INPUT_REQUIRED`, `STALE_QUOTE`, `CONCENTRATION_BREACH`, etc.). A flag that fails a hard gate blocks `TRADE_REVIEW`; informational flags do not become competing states. `REVIEW_REQUIRED` and `SETUP_READY` are removed from the state vocabulary. `INELIGIBLE_ACCOUNT_SIZE` is a reason code, not a state.

**Report-level `summary_state`:** `HAS_TRADE_REVIEW_CANDIDATES` or `NO_TRADE_REVIEW_CANDIDATES`, derived from the three lanes. The latter is not a per-stock status and does **not** mean there are no research-worthy candidates. All `TRADE_REVIEW` securities still need fresh quotes and human judgment before trading.

## 8. Exactly one primary equity success metric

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
7. Only net OOS information ratio evaluates core-model promotion; no simulated output is portrayed as empirical performance.

See `docs/PLAN.md` for the test-first implementation order and `docs/SOURCES.md` for individually verifiable references.
