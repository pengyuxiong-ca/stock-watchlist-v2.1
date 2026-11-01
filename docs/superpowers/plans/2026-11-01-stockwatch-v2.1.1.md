# Stockwatch v2.1.1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking. Every code change follows superpowers:test-driven-development (RED → verify fail → GREEN → verify pass → commit).

**Goal:** a free-data, offline-testable U.S. stock watcher. It ranks stocks weekly, emits research-review signals, logs hypothetical outcomes honestly, and never executes trades or claims predictive validity.

**Architecture:**
- Phase 0 (this plan's T0.x) produces data-feasibility gates, credential handling, the vendor-error taxonomy and an authenticated smoke test.
- T1–T8 build the offline MVP as small, single-purpose modules under `src/stockwatch/`. Data flows as-of (`available_at ≤ asof`) from archived vendor responses through universe, signals, ranking, states, reports and the DecisionLog.

**Tech stack:** Python ≥ 3.12 managed by uv (`requires-python >=3.12`, pinned 3.12); stdlib + pyyaml (Phase 0), pandas/numpy (T3+); pytest. No broker SDKs.

**Spec:** `docs/SPEC.md` (v2.1.1) + `docs/DECISIONS.md` (authoritative; IDs cited per task) + `docs/DATA_FEASIBILITY.md`.

## Global Constraints
- No brokerage execution, no order placement, no account connectors.
- No predictive-validity claims. Outputs are labelled `model_status: UNVALIDATED`, `weights_status: PROVISIONAL`, and `data_mode: synthetic|real`.
- Historical backtest stays `BACKTEST_BLOCKED_DATA`; revisions stay `DISABLED_NO_PIT_VENDOR`.
- Free data only: Massive Basic, SEC EDGAR, Ken French, Alpha Vantage.
- Credentials only from env vars or the gitignored `.env` (DI-9), redacted everywhere. Never commit `data/`, `archive/`, `outputs/` or `.env`.
- Tests run offline: `tests/conftest.py` blocks sockets for every test.
- `available_at` = next regular-session open strictly after acceptance (DI-1). `prevrpt` is never read (DI-2).
- Vendor errors use DI-8 codes; only `NO_DATA` can signal missing market data.

## Review Focus
1. Acceptance-time leakage (UTC→ET conversion, intraday/after-close acceptance). Pinned in T1.
2. Effective-dated vendor metadata re-queried instead of read from the archive. Pinned in T2.
3. Multi-class issuers and ticker reuse. Pinned in T2.
4. Fill optimism: touch fills, stops at the trigger, dividend on the entry day. Pinned in T7.
5. Overstated certainty from overlapping weekly cohorts. Pinned in T7.

## Dependency graph
```
T0.1 docs ─> T0.2 scaffold + gates + credentials + error taxonomy ─> T0.3 smoke test ─> G1 spec review (user sign-off)
 ─> T1 ─> T2 ─> T3 ─> T4 ─┬─> T6 ─> T7 ─> T8 = OFFLINE_MVP
          T1 ─> T5 ───────┘
```

---

### Task T0.1: Authoritative documents ✅ (done in commit "docs: v2.1.1 …")
**Files:** `docs/DATA_FEASIBILITY.md`, `docs/DECISIONS.md`, `docs/SPEC.md` (in place + §10 changelog), `docs/SOURCES.md`, `config/research.yml`, `CLAUDE.md`, `docs/PLAN.md` (superseded banner), this plan.
**Acceptance:**
- Every dataset row has a URL and status.
- Superseded IDs appear only in DECISIONS §9.
- Costs are `PROPOSED`.

### Task T0.2: Scaffold, Phase 0 gates, credentials, vendor-error taxonomy

**Files:**
- Create: `pyproject.toml` (via `uv init --package`), `.python-version`, `src/stockwatch/__init__.py`, `src/stockwatch/config.py`, `src/stockwatch/phase0.py`, `src/stockwatch/credentials.py`, `src/stockwatch/sources/__init__.py`, `src/stockwatch/sources/errors.py`, `config/data_inventory.yml`, `.env.example`
- Test: `tests/conftest.py`, `tests/test_phase0.py`, `tests/test_config.py`, `tests/test_credentials.py`, `tests/test_errors.py`, `tests/test_repo_hygiene.py`

**Interfaces (produced):**
- `config.load_research_config(path: Path) -> dict` raises `ConfigError` when `validation.stop_slippage_bps` is missing/None or `forward_monitoring.min_effective_sample < 20`.
- `phase0.evaluate_gates(inventory: dict, config: dict) -> GateReport`, with `GateReport(data_base: str, data_revisions: str, live_watcher: str, reasons: tuple[str, ...])` frozen; `GateReport.to_json() -> str` (sorted keys, deterministic).
- `credentials.load_api_key(name: str, *, environ: Mapping[str,str] | None = None, dotenv_path: Path | None = None) -> Secret`. `Secret.reveal() -> str`; `repr`/`str` → `Secret('***')`. `credentials.redact(text: str, *secrets: Secret) -> str`. `MissingCredentialError`.
- `sources.errors.classify(status: int | None, body: str, *, requested_date: date | None, now_utc: datetime, history_days: int, result_count: int | None = None, exc: BaseException | None = None) -> VendorError | None` (DECISIONS DI-11; `endpoint` was dropped as unused, `result_count` added for CSV bodies). `VendorError` str-enum: `NOT_YET_AVAILABLE, AUTH_ERROR, ENTITLEMENT_ERROR, HISTORY_WINDOW_EXCEEDED, RATE_LIMITED, NO_DATA, PROVIDER_ERROR`. Returns `None` for a 200 with data.

- [ ] **Step 1: scaffold.** `uv init --package --name stockwatch --python 3.12 .`; `uv add pyyaml`; `uv add --dev pytest`; set `[tool.pytest.ini_options] testpaths=["tests"]`.
- [ ] **Step 2: write the failing tests** (`tests/test_phase0.py` excerpt; the full files are in the repo):
```python
def test_free_inventory_yields_BACKTEST_BLOCKED_DATA(free_inventory, research_config):
    r = evaluate_gates(free_inventory, research_config)
    assert r.data_base == "BACKTEST_BLOCKED_DATA"
    assert "PRICE_HISTORY_TOO_SHORT" in r.reasons

def test_missing_delisting_returns_blocks_backtest(full_inventory, research_config):
    inv = deep_set(full_inventory, "datasets.delisting_returns.available", False)
    assert "NO_DELISTING_RETURNS" in evaluate_gates(inv, research_config).reasons

def test_revisions_disabled_without_pit_vendor(free_inventory, research_config):
    assert evaluate_gates(free_inventory, research_config).data_revisions == "DISABLED_NO_PIT_VENDOR"

def test_null_cost_schedule_blocks(free_inventory, research_config):
    cfg = deep_set(research_config, "validation.entry_slippage_bps", None)
    r = evaluate_gates(free_inventory, cfg)
    assert "UNSET_PHASE0_BLOCKER" in r.reasons and r.live_watcher == "LIVE_WATCHER_BLOCKED"

def test_live_watcher_ready_requires_smoke_test_pass(free_inventory, research_config):
    assert evaluate_gates(free_inventory, research_config).live_watcher == "LIVE_WATCHER_PENDING_SMOKE_TEST"
    passed = deep_set(free_inventory, "smoke_test.status", "PASSED")
    assert evaluate_gates(passed, research_config).live_watcher == "LIVE_WATCHER_READY"
```
- [ ] **Step 3:** `uv run pytest -q` → FAIL (ImportError).
- [ ] **Step 4: minimal implementation.** Pure functions; reasons sorted; no I/O except `load_research_config`.
- [ ] **Step 5:** `uv run pytest -q` → PASS. **Commit** `feat(phase0): data-feasibility gates, credentials, vendor error taxonomy`.

The full RED list for T0.2 is: the gate tests above; `test_two_year_history_insufficient_for_backtest`; `test_gate_report_reproducible`; `test_missing_stop_slippage_is_config_error`; `test_min_effective_sample_below_20_rejected`; credential tests (`env preferred over .env`, `.env fallback`, `missing raises without network`, `redacted in urls/logs/repr`); DI-8 tests (`403 before midnight → NOT_YET_AVAILABLE`, `401 → AUTH_ERROR`, `403 entitlement body → ENTITLEMENT_ERROR`, `old date → HISTORY_WINDOW_EXCEEDED`, `429 → RATE_LIMITED`, `empty 200 → NO_DATA`, `5xx/timeout → PROVIDER_ERROR`, `messages redact key`); `test_gitignore_excludes_data_archive_env`; `test_sockets_blocked_in_tests`.

### Task T0.3: Authenticated smoke test (network; run manually, never in pytest)
**Note (post-review):** gate reasons are prefixed (`DATA_BASE:…`, `LIVE:…`), so the T0.2 excerpts above use un-prefixed names. Check logic lives in `src/stockwatch/smoke_checks.py` (offline-tested in `tests/test_smoke_checks.py`); the script is a thin entry point.
**Files:** `scripts/smoke_test.py`, output `docs/SMOKE_TEST_<YYYY-MM-DD>.md`; raw responses go to `archive/smoke/<date>/` (gitignored).
**Inputs:**
- `MASSIVE_API_KEY` (required).
- `ALPHAVANTAGE_API_KEY` (optional).
- `SEC_USER_AGENT` (required for SEC calls, e.g. `"stockwatch research you@example.com"`, per SEC fair access).
- All three from env or `.env`.

**Behaviour:**
- Massive: ≥ 12.5 s spacing between calls (5 calls/min). Every response gets its HTTP status and `retrieved_at` recorded and is classified via `sources.errors.classify`.
- **Checks:**
  1. Grouped daily for the last completed session (raw + adjusted), for a date > 2 years old (expect `HISTORY_WINDOW_EXCEEDED`), and for the current date if before midnight ET (expect `NOT_YET_AVAILABLE`).
  2. `/v3/reference/tickers?type=CS&market=stocks&active=true&date=<session>&limit=1000`, all pages traversed (counts by `primary_exchange`; FIGI coverage).
  3. `/v3/reference/tickers/types`.
  4. `/stocks/v1/splits` and `/stocks/v1/dividends` (last 30 days; SPY dividends).
  5. `/v3/reference/tickers/{GOOGL,GOOG}` with `share_class_shares_outstanding`.
  6. Raw vs split-adjusted consistency for one recent split (`/v2/aggs/ticker/{T}/range/1/day/...`).
  7. **Completeness:** CS tickers on XNYS/XNAS/XASE vs grouped-bar symbols for the session.
  8. SEC submissions + companyfacts for AAPL (CIK 320193) and GOOGL (CIK 1652044): `acceptanceDateTime` format, presence or absence of `dei:EntityCommonStockSharesOutstanding`.
  9. Alpha Vantage `EARNINGS_CALENDAR` (no symbol, horizon 3month): row count.
  10. Ken French `ME_Breakpoints_CSV.zip`: latest month.
- **Secrets:** the key is never printed; archived URLs pass through `redact`.

**Acceptance:** the report lists each check with PASS / FAIL / BLOCKED(reason code). `config/data_inventory.yml` `smoke_test.status` is updated by hand only after review.

### Gate G1: final specification review (before T1)
- Re-read SPEC + DECISIONS against the smoke-test findings.
- Run the self-review checklist (placeholders, internal consistency, scope, ambiguity) and fix inline.
- Freeze costs (`cost_assumptions_status: FROZEN`).
- Expand T1–T8 below into bite-sized steps with full test code.
- **User sign-off required.**

---

### Tasks T1–T8 (interfaces and RED tests fixed now; step-level expansion at G1)
| Task | Files | Consumes → Produces | RED tests (DECISIONS IDs) |
|---|---|---|---|
| T1 | `models.py`, `asof.py`, `calendar.py` | → enums (7 states, signals, review reasons, outcome codes, `SummaryState`), `SecurityId`/`IssuerId`, `asof_select(facts, asof)`, `available_at_from_acceptance(ts_utc, cal)`, `ExchangeCalendar` | DI-1/2/7, UN-7: next-open-after-acceptance (UTC→ET); intraday acceptance excluded from the same-day close; latest accession wins; restated comparative / 10-K/A invisible before availability; `prevrpt` toggle changes nothing; missing `available_at` never passes; human input after as-of invisible; MLK-holiday session count |
| T2 | `identity.py`, `archive.py`, `universe.py`, `completeness.py` | T1 → `TickerHistory`, `ArchiveReader`, `build_universe(snapshot, bars, breakpoints, filings, cfg)`, `classify_missing_bars(...)` | DI-5/6, UN-1…5: class distinctness; ticker reuse; as-of reads the archive; backfill labelled; ADR/20-F/TXSE excluded; breakpoint ×1e6, latest published; multi-class verified-sum and flags; vendor `market_cap` unused; ADV20 raw × class volume; `UNRESOLVED_MISSING_BAR` default; halt requires evidence; empty symbol response ≠ zero volume; completeness denominator; `PROVIDER_FAILURE` → `INCOMPLETE_DATA`; delisted included before delisting |
| T3 | `returns.py`, `signals.py`, `industry.py` | T2 → `total_return_series`, `features(asof)`, `ff12(sic)` | RT-1, SC-3, UN-6, DI-3/4: dividend on ex-date; `split_to/split_from`; split day no crash; raw vs adjusted flag; special-dividend ex-date from data; TTM CFO from YTD; quality 1/3 unrated; negative yield valid; momentum 240/252; bank SIC adapter; <20 peers unrated; stale financials 180 d; new filing visible before FSDS; FSDS mismatch flag |
| T4 | `ranking.py`, `states.py`, `theses.py` | T3 → `rank(features, cfg)`, `assign_state(...)`, `signals(...)` | WF-1/2, SC-1/2: one test per precedence rule; T10P regardless of state; RRD display only; TRADE_REVIEW requires thesis + entry + gates; invalidation blocks; earnings-window blocks; enum excludes SETUP_READY/REVIEW_REQUIRED; weights PROVISIONAL; sensitivity deterministic |
| T5 | `events.py` | T1 → event ledger | v2.1 event RED set |
| T6 | `report.py` | T4, T5 → Markdown/CSV | v2.1 report RED set; no raw price series; execution-assumption + OHLC caveat printed; operational-only acceptance text; golden files |
| T7 | `fills.py`, `decision_log.py`, `stats.py` | T4 → `simulate_entry(...)`, `DecisionLog`, `summarize(...)` | EN-1/2, RT-1/2, EV-1/2: every fill-model row; zero-slippage labelled modeled; first-day return uses the fill with no dividend; ex-date exit includes dividend; SPY same engine; approval timing and prior TRADE_REVIEW; unfilled logged; exit-delayed; delisted unresolved/approx excluded from primary + Shumway sensitivity labelled; `PENDING_OUTCOME`; cohort cluster; block ≥ horizon; IID rejected; N_eff; `INSUFFICIENT_SAMPLE`; `FEW_CLUSTERS`; streams separate; append-only; mixed data modes refused |
| T8 | `cli.py`, `tests/test_pipeline.py`, `tests/fixtures/e2e/` | all → `stockwatch run` | E2E table (plan §E: securities A–P, five Fridays 2026-01-02…01-30, MLK holiday); byte-identical rerun; synthetic labels |

## Execution handoff
After G1 sign-off, the user chooses the execution mode:
- **Subagent-driven** is recommended: T1–T8 have strict interface dependencies and leakage bugs are costly, so a fresh reviewer per task pays off.
- **Native** is cheaper.
