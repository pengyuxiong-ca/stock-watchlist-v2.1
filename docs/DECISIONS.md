# Decision Register — Stockwatch v2.1.1

**Model version:** `v2.1.1` · **Date:** 2026-11-01 (DI-10/DI-11 added after the Phase 0 code review) · **Status:** approved by the user for implementation (Phase 0 → G1 → T1–T8).
Each topic has exactly **one** authoritative definition below. Earlier review IDs are listed only in §9 (Superseded map).
All thresholds, weights and costs are **hypotheses / provisional engineering policy**, not validated findings.

## 1. Scope
- Free-data U.S. stock watcher: weekly ranking, research-review signals, human decisions.
- **No broker execution, no automated orders, no predictive-validity claims.**
- Historical backtest: `BACKTEST_BLOCKED_DATA` until its data requirements are genuinely met (see `DATA_FEASIBILITY.md` §6).
- Revisions branch: `DISABLED_NO_PIT_VENDOR` (gate stub only).
- CSP lane: deferred to a later release (SPEC §6 retained for reference).

## 2. Data integrity
| ID | Decision |
|---|---|
| **DI-1 SEC as-of** | Facts keyed by (CIK, concept, period start, period end, unit, `accn`). `available_at` = **next regular-session open strictly after `acceptanceDateTime`** (UTC → America/New_York). As-of selection: per (CIK, concept, start, end, unit) the latest accession with `available_at ≤ asof`. `filingDate` is never used as availability. A date-only fact with no acceptance time is lagged to the next session open after that date's close |
| **DI-2 prevrpt** | FSDS `prevrpt` is **never read** by as-of code (it is set retrospectively). Amendment status is derived as-of from submissions history (`form` ending `/A` with its own `available_at`) |
| **DI-3 Live vs history feeds** | Live: submissions API (new accessions) + companyfacts by `accn`. FSDS: historical ingestion and reconciliation only; a mismatch is flagged `FSDS_RECONCILE_MISMATCH`. Ingested FSDS files record Last-Modified + `retrieved_at` |
| **DI-4 Staleness** | `STALE_FINANCIALS` if the most recent required disclosure has `available_at` more than 180 calendar days before as-of |
| **DI-5 Archive** | Every vendor response is archived (gzip JSON + request URL with the key redacted + `retrieved_at`). As-of identity/universe logic reads archives only, never re-queries. Backfilled history is labelled `EFFECTIVE_DATED_BACKFILL` |
| **DI-6 Identity** | `security_id` = `share_class_figi` → `composite_figi` → `cik:{CIK}:class:{first_ticker}` with `SECURITY_ID_PROVISIONAL`. `issuer_id` = CIK. Ticker-history table (ticker, security_id, valid_from, valid_to). Massive symbol format: dot share classes, lowercase `p` preferreds |
| **DI-7 Human inputs** | Thesis and decision files carry `available_at`; files with `available_at` > as-of are invisible to that run |
| **DI-8 Vendor errors** | Taxonomy: `NOT_YET_AVAILABLE` (Massive 403 for a session before 00:00 ET next day), `AUTH_ERROR` (401 / missing or invalid key), `ENTITLEMENT_ERROR` (403 for a plan/endpoint not included), `HISTORY_WINDOW_EXCEEDED` (date older than the plan window, or a 403 saying so), `RATE_LIMITED` (429; backoff recorded), `NO_DATA` (200 with empty results), `PROVIDER_ERROR` (5xx, timeout, malformed). Only `NO_DATA` (after mapping checks) can indicate missing market data |
| **DI-10 Phase 0 gate states** | `data_base` ∈ {`BACKTEST_READY`, `BACKTEST_BLOCKED_DATA`}; `data_revisions` ∈ {`DISABLED_NO_PIT_VENDOR`, `ENHANCED_CANDIDATE_PENDING_DIAGNOSTICS`}; `live_watcher` ∈ {`LIVE_WATCHER_BLOCKED`, `LIVE_WATCHER_PENDING_SMOKE_TEST`, `LIVE_WATCHER_PENDING_COST_FREEZE`, `LIVE_WATCHER_READY`}. Reasons are sorted and prefixed by gate (`DATA_BASE:`, `DATA_REVISIONS:`, `LIVE:`); pending states carry a reason too. Missing inventory entries fail closed. The inventory's `smoke_test.status` ∈ {`NOT_RUN`, `PASSED`, `FAILED`} is set by hand after review (an `INCOMPLETE` smoke run leaves it `NOT_RUN`); any other value blocks the live watcher (`LIVE:INVALID_SMOKE_STATUS`) |
| **DI-11 Smoke/vendor client** | `classify(status, body, *, requested_date, now_utc, history_days, result_count=None, exc=None)`. An empty 200 (`results: []`, or `resultsCount`/`queryCount`/`count` = 0) → `NO_DATA`, or `HISTORY_WINDOW_EXCEEDED` if the date is beyond the plan window. A 200 carrying a vendor notice (`Information`/`Note`/`Error Message`/`status: ERROR`) is never usable data. Archives: one directory per run (`archive/smoke/<UTC timestamp>/`), files never overwritten (`label-2.json.gz`, …). Alpha Vantage requests are never retried (daily quota). Massive auth uses the `Authorization: Bearer` header (no key in URLs). Known residual: `urllib` forwards that header on cross-host redirects; accepted because all calls target a fixed vendor host |
| **DI-9 Credentials** | `load_api_key(name)`: env var first, then the gitignored `.env`. Missing → clear error, no network call. Keys are redacted in logs, exceptions, archived URLs and repr. No vendor data or keys in git |

## 3. Universe and market data
| ID | Decision |
|---|---|
| **UN-1 Base universe** | Massive `type=CS`; primary exchange NYSE / Nasdaq / NYSE American as of the date (TXSE and OTC excluded); issuer files 10-K/10-Q (20-F/40-F filers excluded with reason) |
| **UN-2 Size** | Market cap ≥ latest published Ken French NYSE 20th-percentile breakpoint × 1e6 |
| **UN-3 Liquidity** | ADV20 = mean(raw close × class volume, last 20 completed sessions) ≥ $10M |
| **UN-4 Market cap** | Σ over share classes (verified class shares × class raw close). Unverified class shares → `MCAP_CLASS_SHARES_UNVERIFIED`; a class missing → `MCAP_ESTIMATE_INCOMPLETE`; no estimate → `UNIVERSE_DATA_INCOMPLETE`. Massive `market_cap` is never used |
| **UN-5 Completeness** | Expected set for session d = archived base-universe snapshot for d. Missing bar → `UNRESOLVED_MISSING_BAR` by default. `TRADING_HALT` / `NON_TRADING` only with an evidence record (source + timestamp). `MISSING_SYMBOL` when a mapping fails (empty response). `PROVIDER_FAILURE` on a call error. Completeness = bars ÷ (expected − documented exclusions). Live gate ≥ 98%, else run `INCOMPLETE_DATA` (no new `TRADE_REVIEW`) |
| **UN-6 Industry** | SIC as of filing → FF12; ≥ 20 peers else `UNRATED_PEER_GROUP`; bank/insurer/REIT/utility SIC ranges → `UNRATED_SECTOR_ADAPTER` |
| **UN-7 Calendar** | Session counting uses an exchange calendar including holidays (e.g. 2026-01-19 MLK Day) |

## 4. Scoring
| ID | Decision |
|---|---|
| **SC-1** | Baseline `0.40 quality + 0.30 12-1 momentum + 0.30 valuation`, **PROVISIONAL**; block minimums per SPEC §4; no reweighting for missing blocks |
| **SC-2** | Each report has a sensitivity panel: equal weight, 50/25/25 and 30/35/35, showing top-10 overlap and rank Spearman (diagnostic only) |
| **SC-3** | 12-1 momentum is computed on our total-return series (§6 RT-1) |

## 5. Workflow states and signals
**WF-1 States** (one per security per run; first match wins):
1. `INELIGIBLE` (universe or liquidity failure, with reason codes)
2. `UNRATED_DATA` (coverage, peer or adapter failure; thesis kept on file)
3. `REJECTED` (current thesis `decision: rejected`)
4. `TRADE_REVIEW` (complete thesis **and** entry condition met at as-of close **and** hard gates: data fresh, run complete, no earnings within 5 sessions, no `INVALIDATION_HIT`, rank ≤ 30). Awaits a human; never an order
5. `MONITOR` (complete thesis: thesis, counter-thesis, entry condition, invalidation, next review)
6. `RESEARCH` (draft thesis)
7. `RANKED`

The event lane reaches at most `MONITOR`. A human approval is a DecisionLog event, not a state. Positions are not tracked.

**WF-2 Signals** (computed independently of state; always logged):
- `TOP10_PERSISTENCE`: composite top-10 in two consecutive weekly runs.
- `RESEARCH_REVIEW_DUE`: display flag shown only when no thesis exists.
- Review reasons `REVIEW_DUE:<reason>`: `RANK_ABOVE_30`, `DRAWDOWN_20PCT_FROM_ENTRY`, `NEW_PERIODIC_FILING`, `EARNINGS_WITHIN_5_SESSIONS`, `STALE_DATA`, `THESIS_OLDER_THAN_13_WEEKS`.

**WF-3 Report summary:** `HAS_TRADE_REVIEW_CANDIDATES` / `NO_TRADE_REVIEW_CANDIDATES` is a report-level field only.

## 6. Hypothetical entries, returns and evaluation (no orders)
**EN-1 Entry types:** `IMMEDIATE`, `LIMIT_AT_OR_BELOW L`, `STOP_AT_OR_ABOVE S`, `AFTER_DATE`.
- Signal-based evaluation uses the session after the as-of.
- Approval-based evaluation uses the first session open strictly after `approved_at`. The approval must reference a prior `TRADE_REVIEW` event id and uses the thesis entry type. Single-session attempt.

**EN-2 Fill model** (session `o,h,l`; `e` = entry slippage, `s` = explicit stop slippage):

| Type | Primary (executable at open) | Sensitivity only | Otherwise |
|---|---|---|---|
| IMMEDIATE | `o·(1+e)` | — | — |
| LIMIT L | `o ≤ L` → `min(o·(1+e), L)` | `o > L` and `l < L` → `L`; `l = L` → `INTRADAY_TOUCH_ONLY` (excluded) | `ENTRY_NOT_FILLED` |
| STOP S | `o ≥ S` → `o·(1+s)` | `o < S ≤ h` → `S·(1+s)` | `ENTRY_NOT_TRIGGERED` |

`stop_slippage_bps` must be explicit in config. Zero is allowed only when set explicitly, and the fill is still labelled *modeled, not guaranteed*. Unfilled and untriggered signals are logged.

**RT-1 Returns:**
- First day `c/fill − 1`, with **no dividend** even on the ex-date.
- Later days `(c_t·s_t + d_t)/c_{t−1} − 1`, with `s_t = split_to/split_from` effective on t and `d_t` = raw `cash_amount` whose data-provided ex-date is t.
- An exit on the ex-date includes the dividend.
- Exit at close of session H × (1 − exit slippage).
- SPY uses the same engine and timing (IMMEDIATE at the same open). Intraday sensitivity fills still use the SPY open; this is a documented approximation.

**RT-2 Holding exceptions:**
- Missing exit bar → first available close afterwards, `EXIT_DELAYED_MISSING_BAR`.
- Delisted during hold → `OUTCOME_UNRESOLVED_DELISTED` (no confirmed proceeds) or `OUTCOME_APPROX_DELISTED` (last price only). These are **excluded from primary aggregates**, counted separately, and shown only in labelled sensitivity (last price; Shumway −30% NYSE/AMEX, −55% Nasdaq). Never presented as validated returns.
- `PENDING_OUTCOME` until H sessions have elapsed.

**EV-1 Streams** (reported separately, descriptive only, no pass/fail):
- (a) ranking quality: weekly rank IC (Spearman); top decile − universe vs SPY
- (b) `TOP10_PERSISTENCE` (IMMEDIATE entry)
- (c) signal-based `TRADE_REVIEW`
- (d) approval-based

Horizons: 126 sessions primary; 63 and 252 secondary.

**EV-2 Statistics:**
- Each entry-week cohort is one cluster (cohort mean excess return).
- CI from a calendar-time moving-block bootstrap with block length ≥ horizon in weeks (Newey–West with ≥ h−1 lags as a cross-check). **Never IID.**
- Reports show distinct securities, cohorts and `N_eff = min(floor(span/horizon), cohorts)`.
- `N_eff < min_effective_sample` (default **30**, hard floor **20**) → `INSUFFICIENT_SAMPLE`: point estimate labelled descriptive, no CI.
- 30 ≤ N_eff ≤ 49 → `FEW_CLUSTERS` flag.

**EV-3 Research objective:**
- Net OOS annualized IR vs SPY TR is a **future research objective only**. It is reported with CI, false-pass probability (≈ 33% at 36 months and ≈ 29% at 60 months for true IR = 0) and sensitivity.
- It is never a release gate.

## 7. Costs (PROPOSED; frozen at G1)
| Parameter | Value |
|---|---|
| commission_per_order_usd | 0 |
| entry_slippage_bps | 10 |
| exit_slippage_bps | 10 |
| stop_slippage_bps | 20 (explicit; required) |
| min_effective_sample | 30 (floor 20) |

## 8. Release acceptance (operational, not investment performance)
- **OFFLINE_MVP:**
  1. All tests pass with the socket block on.
  2. Leak suite green.
  3. E2E fixture table matches.
  4. Reruns are byte-identical.
  5. Every row has source IDs, coverage and reasons.
  6. Outputs labelled `synthetic` / `UNVALIDATED` / `PROVISIONAL`.
- **LIVE_MONITORING:**
  1. Smoke test passed.
  2. 4 unattended weekly runs within rate limits.
  3. Completeness ≥ 98% (UN-5).
  4. Split consistency ≥ 99%.
  5. EDGAR accession for every ranked row.
  6. Every signal logged with entry outcome codes.
  7. Monthly 20-security cross-check vs a second free source (close within 0.5%).
  8. EV-2 statistics honoured.

  *Operational reliability only.*
- **RESEARCH_VALIDATION:** blocked.

## 9. Superseded map (review-round IDs → authoritative IDs)
| Old ID | SUPERSEDED_BY |
|---|---|
| C1, C2, R1, D3-live | DI-1, DI-2, DI-3 |
| C3 | DI-6 |
| C4, R8 | RT-1 |
| C5, S2 | UN-4 |
| C6 | UN-1…UN-3 |
| C7 | UN-6 |
| C8 | SC-1, SC-2 |
| C9, Part 3 rule 7, R6 | WF-1, WF-2 |
| C10, R2, R7, S1, S4, S4a | EN-1, EN-2, RT-1 |
| C11, R3, S5 | EV-1, EV-2 |
| C12 | EV-3 |
| C13 | WF-1 (earnings gate live only) |
| C14, S-key | DI-9 |
| C15 | §1 revisions stub |
| C16 | `SOURCES.md` |
| R4 | DI-5 |
| R5, S3 | UN-5 |
| Safeguard (errors) | DI-8 |
| Safeguard (delisting) | RT-2 |
| A1 RANKED, A2 trigger | WF-1, WF-2 |
| A3 forward log | EV-1, EV-2 |
| A4 weekly cadence, A5 sizing, A7 fixtures, A8 CSP | §1, SPEC §10 |
