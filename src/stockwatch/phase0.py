"""Phase 0 data-feasibility gates (SPEC section 2, DATA_FEASIBILITY.md).

Pure functions over the data inventory (``config/data_inventory.yml``) and the research
config. Produces reproducible gate states with sorted, prefixed reason codes.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass
from datetime import date

TRADING_SESSIONS_PER_YEAR = 252
LIVE_INPUTS = ("security_master", "daily_prices", "fundamentals_asfiled", "nyse_breakpoints", "earnings_calendar")
SMOKE_STATUSES = ("NOT_RUN", "PASSED", "FAILED")
COST_KEYS = ("commission_per_order_usd", "entry_slippage_bps", "exit_slippage_bps", "stop_slippage_bps")


@dataclass(frozen=True)
class GateReport:
    data_base: str
    data_revisions: str
    live_watcher: str
    reasons: tuple[str, ...]

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)


def required_backtest_years(config: dict) -> int:
    validation = config["validation"]
    warmup_years = config["universe"]["price_history_sessions"] / TRADING_SESSIONS_PER_YEAR
    months = validation["development_min_months"] + validation["untouched_holdout_min_months"]
    return math.ceil(warmup_years + months / 12)


def _cost_reasons(config: dict, prefix: str) -> list[str]:
    validation = config["validation"]
    if any(validation.get(key) is None for key in COST_KEYS):
        return [f"{prefix}:UNSET_PHASE0_BLOCKER"]
    return []


def _data_base(inventory: dict, config: dict) -> list[str]:
    ds = inventory.get("datasets", {})
    need = required_backtest_years(config)
    master, prices, fundamentals = (ds.get(k, {}) for k in ("security_master", "daily_prices", "fundamentals_asfiled"))
    as_of = date.fromisoformat(str(inventory["as_of"]))
    checks = {
        "SECURITY_MASTER_NO_DELISTED": not master.get("includes_delisted"),
        "NO_SHARE_TYPE_HISTORY": not master.get("share_type_history"),
        "SECURITY_MASTER_HISTORY_TOO_SHORT": master.get("history_years", 0) < need,
        "PRICES_EXCLUDE_DELISTED": not prices.get("includes_delisted"),
        "PRICE_HISTORY_TOO_SHORT": prices.get("history_years", 0) < need,
        "NO_TOTAL_RETURN": not prices.get("total_return_computable"),
        "NO_DELISTING_RETURNS": not ds.get("delisting_returns", {}).get("available"),
        "FUNDAMENTALS_NO_ACCEPTANCE_TIME": not fundamentals.get("acceptance_timestamps"),
        "FUNDAMENTALS_HISTORY_TOO_SHORT": as_of.year - fundamentals.get("history_start_year", as_of.year) < need,
    }
    reasons = [f"DATA_BASE:{code}" for code, failed in checks.items() if failed]
    cost = _cost_reasons(config, "DATA_BASE")
    if not cost and config["validation"].get("cost_assumptions_status") != "FROZEN":
        cost = ["DATA_BASE:COSTS_NOT_FROZEN"]
    return reasons + cost


def _data_revisions(inventory: dict) -> tuple[str, list[str]]:
    consensus = inventory.get("datasets", {}).get("consensus_pit", {})
    if not consensus.get("available"):
        return "DISABLED_NO_PIT_VENDOR", ["DATA_REVISIONS:NO_PIT_VENDOR"]
    if not consensus.get("availability_dates"):
        return "DISABLED_NO_PIT_VENDOR", ["DATA_REVISIONS:NO_AVAILABILITY_DATES"]
    return "ENHANCED_CANDIDATE_PENDING_DIAGNOSTICS", []


def _live_watcher(inventory: dict, config: dict) -> tuple[str, list[str]]:
    ds = inventory.get("datasets", {})
    reasons = [f"LIVE:MISSING_{name.upper()}" for name in LIVE_INPUTS if not ds.get(name, {}).get("available")]
    if not ds.get("fundamentals_asfiled", {}).get("acceptance_timestamps"):
        reasons.append("LIVE:FUNDAMENTALS_NO_ACCEPTANCE_TIME")
    reasons += _cost_reasons(config, "LIVE")
    smoke = inventory.get("smoke_test", {}).get("status", "NOT_RUN")
    if smoke not in SMOKE_STATUSES:
        reasons.append("LIVE:INVALID_SMOKE_STATUS")
    elif smoke == "FAILED":
        reasons.append("LIVE:SMOKE_TEST_FAILED")
    if reasons:
        return "LIVE_WATCHER_BLOCKED", reasons
    if smoke != "PASSED":
        return "LIVE_WATCHER_PENDING_SMOKE_TEST", ["LIVE:SMOKE_TEST_NOT_PASSED"]
    if config["validation"].get("cost_assumptions_status") != "FROZEN":
        return "LIVE_WATCHER_PENDING_COST_FREEZE", ["LIVE:COSTS_NOT_FROZEN"]
    return "LIVE_WATCHER_READY", []


def evaluate_gates(inventory: dict, config: dict) -> GateReport:
    base_reasons = _data_base(inventory, config)
    revisions, revision_reasons = _data_revisions(inventory)
    live, live_reasons = _live_watcher(inventory, config)
    return GateReport(
        data_base="BACKTEST_BLOCKED_DATA" if base_reasons else "BACKTEST_READY",
        data_revisions=revisions,
        live_watcher=live,
        reasons=tuple(sorted(base_reasons + revision_reasons + live_reasons)),
    )
