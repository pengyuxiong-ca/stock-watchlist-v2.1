"""Pure smoke-test logic: completeness, split consistency, French parsing, report rendering."""

import io
import zipfile
from datetime import date

from stockwatch.smoke import (
    CheckResult,
    completeness,
    latest_french_breakpoint,
    overall_status,
    render_report,
    split_consistency,
)


def test_completeness_counts_only_base_exchanges():
    tickers = [
        {"ticker": "AAPL", "primary_exchange": "XNAS"},
        {"ticker": "IBM", "primary_exchange": "XNYS"},
        {"ticker": "XYZ", "primary_exchange": "XASE"},
        {"ticker": "OTCX", "primary_exchange": "OTC"},
    ]
    result = completeness(tickers, bar_symbols={"AAPL", "IBM", "ZZZZ"})
    assert result["expected"] == 3
    assert result["with_bar"] == 2
    assert result["missing_sample"] == ["XYZ"]
    assert result["ratio"] == 2 / 3


def test_completeness_with_no_expected_is_none_ratio():
    assert completeness([], bar_symbols=set())["ratio"] is None


def test_split_consistency_detects_ratio():
    raw = {date(2026, 6, 9): 400.0, date(2026, 6, 10): 101.0}
    adj = {date(2026, 6, 9): 100.0, date(2026, 6, 10): 101.0}
    result = split_consistency(raw, adj, split_date=date(2026, 6, 10), split_from=1, split_to=4)
    assert result["consistent"] is True
    assert result["observed_pre_split_ratio"] == 4.0


def test_split_consistency_flags_mismatch():
    raw = {date(2026, 6, 9): 400.0}
    adj = {date(2026, 6, 9): 400.0}
    result = split_consistency(raw, adj, split_date=date(2026, 6, 10), split_from=1, split_to=4)
    assert result["consistent"] is False


def _french_zip(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("ME_Breakpoints.csv", text)
    return buf.getvalue()


def test_latest_french_breakpoint_reads_last_monthly_row():
    csv = (
        "This file was created using the 202609 CRSP database.\n"
        "\n"
        ",,0-5%,5-10%,10-15%,15-20%\n"
        "202608,  1068,  230.00,  430.00,  770.00, 1080.00\n"
        "202609,  1070,  233.26,  437.59,  773.89, 1085.76\n"
        "\n"
        "Copyright 2026 Eugene F. Fama and Kenneth R. French\n"
    )
    result = latest_french_breakpoint(_french_zip(csv))
    assert result == {"month": "202609", "count_column": 1070, "p20_millions": 1085.76, "p20_usd": 1085.76e6}


def test_overall_status_incomplete_when_credential_missing():
    results = [
        CheckResult("french", "PASS", None, 200, "2026-11-01T17:00:00+00:00", {}),
        CheckResult("massive_grouped", "BLOCKED", "AUTH_ERROR", None, None, {"reason": "MASSIVE_API_KEY not set"}),
    ]
    assert overall_status(results) == "INCOMPLETE"


def test_overall_status_failed_on_any_fail():
    results = [
        CheckResult("a", "PASS", None, 200, "t", {}),
        CheckResult("b", "FAIL", "PROVIDER_ERROR", 500, "t", {}),
    ]
    assert overall_status(results) == "FAILED"


def test_overall_status_passed_when_all_pass():
    assert overall_status([CheckResult("a", "PASS", None, 200, "t", {})]) == "PASSED"


def test_render_report_lists_every_check_and_no_secrets():
    results = [
        CheckResult("french", "PASS", None, 200, "2026-11-01T17:00:00+00:00", {"month": "202609"}),
        CheckResult("massive_grouped", "BLOCKED", "AUTH_ERROR", None, None, {"reason": "MASSIVE_API_KEY not set"}),
    ]
    md = render_report(results, run_at="2026-11-01T17:00:00+00:00")
    assert "| french | PASS |" in md
    assert "| massive_grouped | BLOCKED | AUTH_ERROR |" in md
    assert "Overall: **INCOMPLETE**" in md
    assert "not investment performance" in md
