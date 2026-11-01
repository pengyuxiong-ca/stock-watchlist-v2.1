# Implementation Plan v2.1 — Data-Gated, Test-First

> **SUPERSEDED (v2.1.1, 2026-11-01)** by `docs/superpowers/plans/2026-11-01-stockwatch-v2.1.1.md` and `docs/DECISIONS.md`. Kept for history only.

**Date:** 2026-11-01  
**Status:** Proposed, not executed. This structure follows the useful spec-first / RED–GREEN–REFACTOR discipline; it does **not** assert that the Superpowers plugin has been run.  
**Spec:** `docs/SPEC.md`  
**Source register:** `docs/SOURCES.md`

## Dependency order (critical path)

```text
0 Data provenance/vendor feasibility + freeze research objective
  ├── BLOCK if historical universe/delistings, PIT fundamentals or prices absent
  ↓
1 Models + as-of timestamps
  ↓
2 Historical universe & eligibility denominator
  ↓
3 Base features + missingness + training-only correlation / incremental diagnostics
  ↓
4 Core baseline score & candidate state machine
  ├── 5 Catalyst ledger / event-only pathway
  └── 6 Manual account + CSP risk pathway
  ↓
7 Auditable report and source registry
  ↓
8 Original PIT walk-forward + frozen holdout (only if Task 0 passes)
  ↓
9 Integration, paper-monitoring readiness / review
```

Each task uses an explicit `RED` failing test case, a minimal `GREEN` implementation, and a design review/commit gate. Do **not** run a historical "test" using synthetic returns while implying it validates a strategy. It is acceptable to build the offline fixture-driven MVP even while the real-data backtest is blocked.

### Task 0 — Data and objective feasibility (**before any ranking code is approved**)

**Outputs:** `docs/DATA_FEASIBILITY.md`, `docs/DECISIONS.md`, frozen `config/research.yml`, source/rights table; `BACKTEST_BLOCKED_DATA` unless all required PIT sources are satisfactory.

- Inventory exchange membership and delisting sources, adjusted/raw prices, as-filed fundamentals and optional PIT consensus history; check required start/end dates, timestamps, pricing and licensing.
- Define month-end and next-tradable-session convention, whether financial facts are as-filed, accepted/available timestamps, symbol/CIK link history and corporate actions.
- Freeze *one* primary objective: **net OOS annualized information ratio vs SPY total return**, fixed top-50 equal-weight monthly rebalance, >0.25 provisional promotion cutoff, >=36-month untouched holdout. All costs must be frozen before holdout.
- Mark revisions `DISABLED_NO_PIT_VENDOR` until licensed PIT series passes coverage inspection.
- **RED:** historical study falsely allowed without delisted universe, or source does not provide original consensus availability dates; a fake zero-cost schedule passes.
- **GREEN:** gate gives reproducible `BLOCKED`/`READY` and reason codes; freeze decision log and data-license evidence.
- **Exit:** offline implementation can proceed regardless, but Task 8 cannot begin until the Phase 0 real-data gate passes.

### Task 1 — Typed records and as-of security

**Files:** `src/stockwatch/models.py`, `asof.py`, `tests/test_asof.py`.

- Required fields: stable security ID, historical ticker, source URI/accession, observed and public-availability times, value/unit/quality tag. Timestamp-aware UTC with local event time preserved.
- **RED:** 2026-restated fiscal 2024 value is visible in 2024; an after-close filing enters the already completed session; absent `available_at` silently passes.
- **GREEN:** filter records using `available_at <= asof`, and store multiple filing versions; day-only dates conservatively lag one tradable session.
- **Exit:** timestamp boundary and corporate-action mapping tests pass.

### Task 2 — Explicit historical universe and denominator

**Files:** `universe.py`, `tests/test_universe.py`.

- Apply exchange & security-type membership **as of t**. Exclude ADR, funds, preferred, warrants, pre-merger SPAC shells, etc. Include companies that later failed or delisted.
- Calculate size breakpoint with NYSE-only common stock denominator on t, applying the cutoff to eligible NYSE/Nasdaq/NYSE American listings. Report NYSE denominator and sample size. Calculate $10m ADV20 with valid actual 20-day observations.
- **RED:** present-day listing incorrectly excludes a company that delisted five years ago; NYSE breakpoint incorrectly includes Nasdaq shares; missing historical cap silently turns into current cap; shares-volume rather than dollar-volume used.
- **GREEN:** point-in-time inclusion table and exclusions; no fabricated denominator.
- **Exit:** equal historical input yields identical universe, membership counts and reason codes.

### Task 3 — Feature completeness **and overlap diagnostics before combination**

**Files:** `signals.py`, `diagnostics.py`, `tests/test_signals.py`, `tests/test_diagnostics.py`.

- Implement minimum evidence: >=240/252 valid daily price observations and t−252/t−21 endpoints; >=2/3 quality metrics using as-filed TTM values; >=1/2 valuation metrics; valid as-of sector and min 20 peers. Record 2/3, 1/2 coverage etc.
- Calculate 12–1 price total-return rank. Validate negative earnings and free cash flow yield are negative values rather than `UNKNOWN` when facts exist.
- Produce training-only cross-sectional Spearman correlation of revisions vs price momentum and other related features, plus incremental rank IC when PIT consensus is available. Pre-register threshold: >=0.70 absolute median rho or <80% revision coverage => **block enhanced combination**. Minimum 24 training monthly slices, 100 valid names each; otherwise enhanced study is inconclusive and disabled.
- **RED:** missing quality subfield yields full weight when only 1/3 exists; future filing included in TTM; 20% sector cohort of fewer than 20 ranked as full population; correlated synthetic revision/price signals are labeled independent; training diagnostics accidentally read final holdout.
- **GREEN:** exact block thresholds and source coverage; diagnostic report generated before any enhanced scoring approval.
- **Exit:** `BASELINE_READY` for qualifying records; `ENHANCED_DISABLED` unless objective evidence supports it.

### Task 4 — Fixed baseline score and state machine

**Files:** `ranking.py`, `states.py`, `tests/test_ranking.py`, `tests/test_states.py`.

- Baseline is **40% quality / 30% 12–1 price momentum / 30% valuation**. It is *not* claimed optimal. No revisions are required.
- Enhanced candidate formula 35% quality / 30% valuation / 20% price momentum / 15% revision only after Task 0 data gate and Task 3 training diagnostics; no post-hoc auto weights.
- Implement exact six states: `INELIGIBLE`, `UNRATED_DATA`, `RESEARCH`, `MONITOR`, `TRADE_REVIEW`, `REJECTED`; per-stock `risk_flags` separate. `NO_TRADE_REVIEW_CANDIDATES` is a report-wide summary, never a stock state.
- **RED:** missing component silently reweighted; `SETUP_READY` or `REVIEW_REQUIRED` allowed in state enum; `TRADE_REVIEW` assigned without passing risk/data gates.
- **GREEN:** deterministic composite components, auditable transition reasons, separate report-level aggregation.
- **Exit:** every ranked candidate has 3 score blocks and coverage; every unranked candidate has explicit reason.

### Task 5 — Event-only and catalyst evidence lane

**Files:** `events.py`, `tests/test_events.py`.

- Maintain proof URLs with issuer/regulator authority, released-at, expected date, `CONFIRMED`/`EXPECTED`/`UNCONFIRMED`, unmet prerequisites, financing risk and scenario notes.
- **RED:** speculation labeled official; an event with unknown date becomes confirmed; pre-revenue company gets a fabricated quality score.
- **GREEN:** verified ledger with manually entered, dated scenarios and no automatic bullish bonus.
- **Exit:** a newly listed catalyst stock can appear in `MONITOR` despite not qualifying for a 252-session baseline rank.

### Task 6 — CSP, account data and account-size floor

**Files:** `options.py`, `portfolio.py`, `tests/test_options.py`, `tests/test_portfolio.py`.

- Use **manual-only account snapshots** containing account NLV, cash, other collateral, open obligations and timestamp. Refuse `TRADE_REVIEW` if required account inputs are absent or stale.
- Validate actual contract multiplier and deliverable, quotes, orderable limit-price assumptions, expiration/corporate events, exact full-assignment cash reserve and portfolio concentration across both account views.
- Conservative proposed cap: new single-name full-assignment obligation <=15% **account NLV**; correlated theme <=30% consolidated NLV; keep documented cash buffer. A single standard $50-strike contract requires $5,000 and >=$33,333.34 account NLV under the 15% default. Never bend the cap without an explicitly approved versioned policy change.
- **RED:** account with $8,000 NLV incorrectly passes a standard $50 strike; one standard $50 contract uses $50, not $5,000; adjusted deliverable assumed 100; committed collateral reused for two puts; manual snapshot absent but entry marked trade-review ready.
- **GREEN:** `INELIGIBLE` with `INELIGIBLE_ACCOUNT_SIZE` or `ACCOUNT_INPUT_REQUIRED` reason as applicable, or complete suitability calculation including -20/-40/-60% and zero-value stress.
- **Exit:** no impossible contract is promoted; no brokerage credentials retrieved or stored.

### Task 7 — Source-traceable ranked and unranked reports

**Files:** `report.py`, `tests/test_report.py`, `docs/SOURCES.md`.

- Every score, event and investor assumption includes stable source ID, URL, title, publication/retrieval time, and verified vs provisional classification.
- Separate quality-ranked, event-only, and CSP suitability lists; expose a visible unranked section and exclusion counts. Candidate state distinct from report summary and risk flags.
- **RED:** claim cites NBER homepage instead of exact paper; source labelled `OpenAI / SEC`; missing factual source or undocumented `available_at`; `NO_TRADE_REVIEW_CANDIDATES` incorrectly assigned to a security.
- **GREEN:** Markdown/CSV and machine-readable provenance; no false primary-source attribution.
- **Exit:** sample reports show reproducible as-of & source trail.

### Task 8 — Actual historical validation, not synthetic performance

**Files:** `backtest.py`, `validation.py`, `tests/test_backtest.py`.

**PRECONDITION:** Task 0 confirms genuine historical universe, delistings, adjusted prices, source-versioned fundamentals and price/cost feeds. If not, output `BACKTEST_BLOCKED_DATA` and do not produce empirical metrics.

- Do month-end signal calculation then next-tradable-session simulated execution; equal-weight top 50, frozen cost schedule, benchmark SPY total return.
- Walk-forward on development data. Do not use the final >=36-month holdout for feature selection, overlap thresholds, weight tuning, universe thresholds or cost calibration.
- Exactly one primary selection number: **net OOS annualized information ratio versus SPY**. Pre-declared paper-monitoring hurdle IR >0.25; diagnostics include drawdown, turnover, alpha, beta, rank IC and confidence intervals but do not override the primary selection rule or become cherry-picked substitute objectives.
- Before opening the untouched holdout, **freeze one champion** model based only on development data (baseline by default; enhanced only if Task 3 evidence supports it). Only the frozen champion is eligible for the primary promotion verdict. An enhanced-versus-baseline holdout comparison may be descriptive but must not select a new winner on that same holdout.
- **RED:** look-ahead from revised filing; missing delisted return; assumed midpoint fills; scoring at end of session executing on the same close; multiple signals chosen by the untouched holdout; simulated fixtures reported as real returns.
- **GREEN:** reproducible net-of-cost attribution and preregistered holdout result, or explicit blocked status.
- **Exit:** document hypothesis failures and data limitations; any pass moves to *paper monitoring*, never automatic execution.

### Task 9 — Integration release / deployment decision

**Files:** `tests/test_pipeline.py`, `docs/RELEASE_REVIEW.md`.

- Synthetic end-to-end fixture: listed profitable company, newly listed event-only company, no-consensus stock, delisted stock, stale filing, stale account snapshot, $50-standard option, adjusted option and rejected event claim.
- **RED:** pipeline emits fabricated score, incorrect stock state, rank based on post-event data or fabricated empirical backtest.
- **GREEN:** reproducible example output and full unit-test pass; release docs note synthetic vs real runs.
- **Exit:** `OFFLINE_MVP` first; only after actual PIT pass `VALIDATION_REVIEW`; then prospective `PAPER_MONITORING`; real-trade tooling requires separate user authorization and fresh market/account inputs.

## Completion checklist

- [ ] Data-license and source-availability gate completed before full backtest
- [ ] Universe membership and **NYSE** breakpoint denominators reproducible historically
- [ ] Missingness thresholds coded and covered by tests; insufficient data remains visible
- [ ] Feature overlap analysis present in Task 3 and uses training data only
- [ ] Revision branch off by default with documented fallback
- [ ] One pre-registered equity success metric and frozen execution/cost schedule
- [ ] Candidate enum, flag enum and report status are distinct types
- [ ] CSP manual account inputs and one-contract size-floor test pass
- [ ] Exact paper/source URLs retained; claims linked to source IDs
- [ ] All validations distinguish synthetic fixtures from authentic historical observations

**First Claude Code instruction:** inspect `docs/SPEC.md`, `docs/ISSUE_RESOLUTIONS.md`, `config/research.yml`, `docs/SOURCES.md`, and this plan; enter plan mode; complete Task 0's data-feasibility matrix and tests for its blocking states; do not start feature engineering or report a backtest result before data feasibility has been resolved.
