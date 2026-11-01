"""DI-8 vendor error taxonomy: unavailable data is never confused with auth/entitlement/window errors."""

import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from stockwatch.credentials import Secret
from stockwatch.sources.errors import VendorError, backoff_seconds, classify, format_error

ET = ZoneInfo("America/New_York")
TWO_YEARS = 730


def at_et(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=ET).astimezone(timezone.utc)


def body(obj):
    return json.dumps(obj)


def test_403_before_midnight_is_not_yet_available():
    code = classify(403, body({"status": "NOT_AUTHORIZED"}), requested_date=date(2026, 10, 30),
                    now_utc=at_et(2026, 10, 30, 23, 54), history_days=TWO_YEARS)
    assert code is VendorError.NOT_YET_AVAILABLE


def test_403_after_midnight_recent_date_is_entitlement_error():
    code = classify(403, body({"status": "NOT_AUTHORIZED", "message": "You are not entitled to this data. Please upgrade your plan"}),
                    requested_date=date(2026, 10, 30), now_utc=at_et(2026, 10, 31, 0, 5), history_days=TWO_YEARS)
    assert code is VendorError.ENTITLEMENT_ERROR


def test_old_date_is_history_window_exceeded():
    code = classify(403, body({"status": "NOT_AUTHORIZED"}), requested_date=date(2023, 1, 3),
                    now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS)
    assert code is VendorError.HISTORY_WINDOW_EXCEEDED


def test_403_body_mentioning_timeframe_is_history_window_exceeded():
    code = classify(403, body({"message": "Your plan doesn't include this data timeframe."}),
                    requested_date=None, now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS)
    assert code is VendorError.HISTORY_WINDOW_EXCEEDED


def test_401_is_auth_error():
    code = classify(401, body({"status": "ERROR", "error": "Unknown API Key"}), requested_date=None,
                    now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS)
    assert code is VendorError.AUTH_ERROR


def test_429_is_rate_limited():
    code = classify(429, "", requested_date=None, now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS)
    assert code is VendorError.RATE_LIMITED


def test_backoff_is_deterministic_and_capped():
    assert [backoff_seconds(a) for a in range(4)] == [12.5, 25.0, 50.0, 100.0]
    assert backoff_seconds(10) == 300.0


def test_alpha_vantage_200_rate_limit_note_is_rate_limited():
    note = body({"Information": "We have detected your API key and our standard API rate limit is 25 requests per day."})
    code = classify(200, note, requested_date=None, now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS)
    assert code is VendorError.RATE_LIMITED


def test_alpha_vantage_200_invalid_key_is_auth_error():
    msg = body({"Error Message": "the parameter apikey is invalid or missing."})
    code = classify(200, msg, requested_date=None, now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS)
    assert code is VendorError.AUTH_ERROR


def test_empty_200_is_no_data():
    code = classify(200, body({"status": "OK", "resultsCount": 0, "results": []}), requested_date=date(2026, 10, 30),
                    now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS)
    assert code is VendorError.NO_DATA


def test_200_with_results_is_not_an_error():
    code = classify(200, body({"status": "OK", "results": [{"T": "AAPL"}]}), requested_date=None,
                    now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS)
    assert code is None


def test_csv_200_uses_explicit_row_count():
    now = at_et(2026, 11, 1, 12, 0)
    assert classify(200, "symbol,name\n", requested_date=None, now_utc=now, history_days=TWO_YEARS, result_count=0) is VendorError.NO_DATA
    assert classify(200, "symbol,name\nAAPL,Apple\n", requested_date=None, now_utc=now, history_days=TWO_YEARS, result_count=1) is None


def test_malformed_200_is_provider_error():
    code = classify(200, "<html>oops", requested_date=None, now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS)
    assert code is VendorError.PROVIDER_ERROR


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_5xx_is_provider_error(status):
    code = classify(status, "", requested_date=None, now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS)
    assert code is VendorError.PROVIDER_ERROR


def test_timeout_is_provider_error():
    code = classify(None, "", requested_date=None, now_utc=at_et(2026, 11, 1, 12, 0), history_days=TWO_YEARS,
                    exc=TimeoutError("read timed out"))
    assert code is VendorError.PROVIDER_ERROR


def test_error_messages_redact_key():
    secret = Secret("sk_live_ABC123xyz")
    msg = format_error(VendorError.AUTH_ERROR, "https://api.massive.com/v3/reference/tickers?apiKey=sk_live_ABC123xyz", secret)
    assert "sk_live_ABC123xyz" not in msg
    assert "AUTH_ERROR" in msg


# --- Review fixes (Phase 0 code review, Important 1-3) ---

NOW_MID = at_et(2026, 11, 27, 12, 0)


@pytest.mark.parametrize(
    "payload",
    [
        {"status": "OK", "queryCount": 0, "resultsCount": 0, "adjusted": True},  # aggs with no results key
        {"status": "OK", "resultsCount": 0},
        {"status": "OK", "count": 0},
    ],
)
def test_empty_200_without_results_key_is_no_data(payload):
    code = classify(200, body(payload), requested_date=date(2026, 11, 26), now_utc=NOW_MID, history_days=TWO_YEARS)
    assert code is VendorError.NO_DATA


def test_premium_notice_is_entitlement_error():
    notice = body({"Information": "Thank you for using Alpha Vantage! This is a premium endpoint."})
    code = classify(200, notice, requested_date=None, now_utc=NOW_MID, history_days=TWO_YEARS)
    assert code is VendorError.ENTITLEMENT_ERROR


@pytest.mark.parametrize(
    "payload",
    [
        {"Error Message": "Invalid API call. Please retry or visit the documentation."},
        {"Note": "Something unexpected happened."},
        {"status": "ERROR", "error": "Internal failure"},
    ],
)
def test_unmatched_vendor_notice_is_never_usable_data(payload):
    code = classify(200, body(payload), requested_date=None, now_utc=NOW_MID, history_days=TWO_YEARS)
    assert code is VendorError.PROVIDER_ERROR


def test_empty_200_for_out_of_window_date_is_history_window_exceeded():
    code = classify(200, body({"status": "OK", "results": []}), requested_date=date(2023, 1, 3),
                    now_utc=NOW_MID, history_days=TWO_YEARS)
    assert code is VendorError.HISTORY_WINDOW_EXCEEDED


def test_200_with_data_for_old_date_is_still_usable():
    code = classify(200, body({"status": "OK", "results": [{"T": "AAPL"}]}), requested_date=date(2023, 1, 3),
                    now_utc=NOW_MID, history_days=TWO_YEARS)
    assert code is None
