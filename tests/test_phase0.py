"""Phase 0 data-feasibility gates (SPEC section 2; DATA_FEASIBILITY.md)."""

import copy
from pathlib import Path

import pytest
import yaml

from stockwatch.config import load_research_config
from stockwatch.phase0 import evaluate_gates, required_backtest_years

ROOT = Path(__file__).resolve().parents[1]


def deep_set(data: dict, dotted: str, value):
    out = copy.deepcopy(data)
    node = out
    *parents, leaf = dotted.split(".")
    for key in parents:
        node = node[key]
    node[leaf] = value
    return out


def _base(report):
    return [r for r in report.reasons if r.startswith("DATA_BASE:")]


@pytest.fixture
def free_inventory():
    return yaml.safe_load((ROOT / "config" / "data_inventory.yml").read_text())


@pytest.fixture
def research_config():
    return load_research_config(ROOT / "config" / "research.yml")


@pytest.fixture
def full_inventory(free_inventory):
    """A hypothetical licensed inventory that satisfies every backtest requirement."""
    inv = copy.deepcopy(free_inventory)
    inv["datasets"]["security_master"]["history_years"] = 20
    inv["datasets"]["daily_prices"]["history_years"] = 20
    inv["datasets"]["delisting_returns"]["available"] = True
    inv["datasets"]["fundamentals_asfiled"]["history_start_year"] = 2000
    return inv


@pytest.fixture
def frozen_config(research_config):
    return deep_set(research_config, "validation.cost_assumptions_status", "FROZEN")


def test_required_backtest_years_from_config(research_config):
    # 252-session warm-up (1y) + 24 development months (2y) + 36 holdout months (3y)
    assert required_backtest_years(research_config) == 6


def test_free_inventory_yields_BACKTEST_BLOCKED_DATA(free_inventory, research_config):
    report = evaluate_gates(free_inventory, research_config)
    assert report.data_base == "BACKTEST_BLOCKED_DATA"
    assert "DATA_BASE:PRICE_HISTORY_TOO_SHORT" in report.reasons
    assert "DATA_BASE:NO_DELISTING_RETURNS" in report.reasons


def test_two_year_history_insufficient_for_backtest(full_inventory, frozen_config):
    inv = deep_set(full_inventory, "datasets.daily_prices.history_years", 2)
    report = evaluate_gates(inv, frozen_config)
    assert report.data_base == "BACKTEST_BLOCKED_DATA"
    assert _base(report) == ["DATA_BASE:PRICE_HISTORY_TOO_SHORT"]


def test_missing_delisting_returns_blocks_backtest(full_inventory, frozen_config):
    inv = deep_set(full_inventory, "datasets.delisting_returns.available", False)
    report = evaluate_gates(inv, frozen_config)
    assert report.data_base == "BACKTEST_BLOCKED_DATA"
    assert _base(report) == ["DATA_BASE:NO_DELISTING_RETURNS"]


def test_security_master_without_delisted_blocks_backtest(full_inventory, frozen_config):
    inv = deep_set(full_inventory, "datasets.security_master.includes_delisted", False)
    assert "DATA_BASE:SECURITY_MASTER_NO_DELISTED" in evaluate_gates(inv, frozen_config).reasons


def test_fundamentals_without_acceptance_time_block_backtest(full_inventory, frozen_config):
    inv = deep_set(full_inventory, "datasets.fundamentals_asfiled.acceptance_timestamps", False)
    assert "DATA_BASE:FUNDAMENTALS_NO_ACCEPTANCE_TIME" in evaluate_gates(inv, frozen_config).reasons


def test_full_inventory_with_frozen_costs_is_backtest_ready(full_inventory, frozen_config):
    report = evaluate_gates(full_inventory, frozen_config)
    assert report.data_base == "BACKTEST_READY"


def test_proposed_costs_block_backtest(full_inventory, research_config):
    report = evaluate_gates(full_inventory, research_config)
    assert report.data_base == "BACKTEST_BLOCKED_DATA"
    assert "DATA_BASE:COSTS_NOT_FROZEN" in report.reasons


def test_revisions_disabled_without_pit_vendor(free_inventory, research_config):
    report = evaluate_gates(free_inventory, research_config)
    assert report.data_revisions == "DISABLED_NO_PIT_VENDOR"


def test_consensus_without_availability_dates_disables_revisions(free_inventory, research_config):
    inv = deep_set(free_inventory, "datasets.consensus_pit.available", True)
    report = evaluate_gates(inv, research_config)
    assert report.data_revisions == "DISABLED_NO_PIT_VENDOR"
    assert "DATA_REVISIONS:NO_AVAILABILITY_DATES" in report.reasons


def test_null_cost_schedule_blocks(free_inventory, research_config):
    cfg = deep_set(research_config, "validation.entry_slippage_bps", None)
    report = evaluate_gates(free_inventory, cfg)
    assert "DATA_BASE:UNSET_PHASE0_BLOCKER" in report.reasons
    assert "LIVE:UNSET_PHASE0_BLOCKER" in report.reasons
    assert report.live_watcher == "LIVE_WATCHER_BLOCKED"


def test_live_watcher_pending_until_smoke_test(free_inventory, research_config):
    report = evaluate_gates(free_inventory, research_config)
    assert report.live_watcher == "LIVE_WATCHER_PENDING_SMOKE_TEST"


def test_live_watcher_ready_requires_smoke_test_pass(free_inventory, frozen_config):
    passed = deep_set(free_inventory, "smoke_test.status", "PASSED")
    assert evaluate_gates(passed, frozen_config).live_watcher == "LIVE_WATCHER_READY"


def test_live_watcher_requires_frozen_costs(free_inventory, research_config):
    passed = deep_set(free_inventory, "smoke_test.status", "PASSED")
    assert evaluate_gates(passed, research_config).live_watcher == "LIVE_WATCHER_PENDING_COST_FREEZE"


def test_failed_smoke_test_blocks_live(free_inventory, frozen_config):
    failed = deep_set(free_inventory, "smoke_test.status", "FAILED")
    report = evaluate_gates(failed, frozen_config)
    assert report.live_watcher == "LIVE_WATCHER_BLOCKED"
    assert "LIVE:SMOKE_TEST_FAILED" in report.reasons


def test_missing_live_input_blocks_live(free_inventory, frozen_config):
    inv = deep_set(free_inventory, "datasets.earnings_calendar.available", False)
    inv = deep_set(inv, "smoke_test.status", "PASSED")
    report = evaluate_gates(inv, frozen_config)
    assert report.live_watcher == "LIVE_WATCHER_BLOCKED"
    assert "LIVE:MISSING_EARNINGS_CALENDAR" in report.reasons


def test_gate_report_reproducible(free_inventory, research_config):
    first = evaluate_gates(free_inventory, research_config)
    second = evaluate_gates(copy.deepcopy(free_inventory), copy.deepcopy(research_config))
    assert first == second
    assert first.to_json() == second.to_json()
    assert list(first.reasons) == sorted(first.reasons)


def test_missing_dataset_fails_closed(free_inventory, frozen_config):
    inv = copy.deepcopy(free_inventory)
    del inv["datasets"]["earnings_calendar"]
    del inv["datasets"]["delisting_returns"]
    report = evaluate_gates(inv, frozen_config)
    assert report.live_watcher == "LIVE_WATCHER_BLOCKED"
    assert "LIVE:MISSING_EARNINGS_CALENDAR" in report.reasons
    assert "DATA_BASE:NO_DELISTING_RETURNS" in report.reasons


def test_pending_states_carry_reason(free_inventory, research_config):
    assert "LIVE:SMOKE_TEST_NOT_PASSED" in evaluate_gates(free_inventory, research_config).reasons
    passed = deep_set(free_inventory, "smoke_test.status", "PASSED")
    assert "LIVE:COSTS_NOT_FROZEN" in evaluate_gates(passed, research_config).reasons


def test_unknown_smoke_status_blocks_live(free_inventory, frozen_config):
    inv = deep_set(free_inventory, "smoke_test.status", "PASS")
    report = evaluate_gates(inv, frozen_config)
    assert report.live_watcher == "LIVE_WATCHER_BLOCKED"
    assert "LIVE:INVALID_SMOKE_STATUS" in report.reasons
