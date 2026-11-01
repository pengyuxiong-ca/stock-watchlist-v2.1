"""Offline drive of the smoke-test checks with canned vendor responses (review Important 4).

No network: a fake transport routes by URL. Verifies holiday step-back, expected-error probes,
429 recovery, per-check exception isolation, Alpha Vantage quota handling and secret hygiene.
"""

import io
import json
import zipfile
from datetime import datetime, timezone

from stockwatch.credentials import Secret
from stockwatch.smoke_checks import check_alpha_vantage, check_french, check_massive, check_sec, run_all

KEY = Secret("sk_live_ABC123xyz")
AV = Secret("AVKEY987654")
UA = Secret("stockwatch research tester@example.com")
# Saturday 2026-11-28 12:00 ET -> last completed weekday Friday 11-27; Thursday 11-26 is Thanksgiving.
NOW = datetime(2026, 11, 28, 17, 0, tzinfo=timezone.utc)


def j(obj):
    return json.dumps(obj)


TICKERS = [
    {"ticker": "AAPL", "primary_exchange": "XNAS", "share_class_figi": "BBG001S5N8V8", "cik": "0000320193"},
    {"ticker": "IBM", "primary_exchange": "XNYS", "share_class_figi": "BBG001S5S399", "cik": "0000051143"},
    {"ticker": "SPLT", "primary_exchange": "XNYS", "share_class_figi": None, "cik": "1"},
]


def massive_routes(overrides=None):
    routes = {
        "/grouped/locale/us/market/stocks/2026-11-27?adjusted=false": (200, j({"status": "OK", "results": [
            {"T": "AAPL", "c": 1.0}, {"T": "IBM", "c": 1.0}, {"T": "SPLT", "c": 1.0}, {"T": "BRK.B", "c": 1.0}]})),
        "/grouped/locale/us/market/stocks/2026-11-27?adjusted=true": (200, j({"status": "OK", "results": [{"T": "AAPL"}]})),
        "/grouped/locale/us/market/stocks/2023-": (403, j({"status": "NOT_AUTHORIZED", "message": "plan timeframe"})),
        "/grouped/locale/us/market/stocks/2026-11-28": (200, j({"status": "OK", "queryCount": 0, "resultsCount": 0})),
        "/v3/reference/tickers?market=stocks&type=CS&active=true&date=2023-": (403, j({"status": "NOT_AUTHORIZED"})),
        "/v3/reference/tickers?market=stocks&type=CS": (200, j({"status": "OK", "results": TICKERS})),
        "/v3/reference/tickers/types": (200, j({"results": [{"code": "CS"}, {"code": "ADRC"}]})),
        "/stocks/v1/splits": (200, j({"results": [
            {"ticker": "SPLT", "execution_date": "2026-11-20", "split_from": 1, "split_to": 4}]})),
        "/stocks/v1/dividends?ticker=SPY": (200, j({"results": [
            {"ex_dividend_date": d, "cash_amount": 1.8} for d in ("2026-09-19", "2026-06-20", "2026-03-20")]})),
        "/stocks/v1/dividends?ex_dividend_date": (200, j({"results": [{"ticker": "AAPL"}], "next_url": "https://api.massive.com/next"})),
        "/v3/reference/tickers/GOOGL": (200, j({"results": {"share_class_shares_outstanding": 5.8e9,
                                                            "weighted_shares_outstanding": 12.1e9, "share_class_figi": "X"}})),
        "/v3/reference/tickers/GOOG": (200, j({"results": {"share_class_shares_outstanding": 5.5e9,
                                                           "weighted_shares_outstanding": 12.1e9, "share_class_figi": "Y"}})),
        "/v2/aggs/ticker/SPLT/range/1/day/2026-11-10/2026-11-25?adjusted=false": (200, j({"results": [
            {"t": 1795122000000, "c": 400.0}]})),  # 2026-11-19 ET
        "/v2/aggs/ticker/SPLT/range/1/day/2026-11-10/2026-11-25?adjusted=true": (200, j({"results": [
            {"t": 1795122000000, "c": 100.0}]})),
    }
    routes.update(overrides or {})
    return routes


def fake_transport(routes, calls):
    def transport(url, headers):
        calls.append((url, dict(headers)))
        for fragment, response in routes.items():
            if fragment in url:
                if isinstance(response, list):
                    item = response.pop(0) if len(response) > 1 else response[0]
                else:
                    item = response
                if isinstance(item, BaseException):
                    raise item
                return item
        return 404, j({"status": "NOT_FOUND"})

    return transport


def by_name(results):
    return {r.name: r for r in results}


def run_massive(tmp_path, overrides=None):
    calls = []
    results = check_massive(KEY, tmp_path, transport=fake_transport(massive_routes(overrides), calls),
                            now_utc=lambda: NOW, min_interval_s=0)
    return by_name(results), calls


def test_holiday_step_back_and_grouped_requires_bars(tmp_path):
    overrides = {"/grouped/locale/us/market/stocks/2026-11-27?adjusted=false":
                 (200, j({"status": "OK", "queryCount": 0, "resultsCount": 0}))}
    res, _ = run_massive(tmp_path, overrides)
    raw = res["massive_grouped_daily_raw"]
    assert raw.status == "FAIL" and raw.detail["bars"] == 0


def test_happy_path_core_checks_pass(tmp_path):
    res, calls = run_massive(tmp_path)
    for name in ("massive_grouped_daily_raw", "massive_history_window_probe", "massive_not_yet_available_probe",
                 "massive_tickers_cs_paginated", "completeness_cs_vs_grouped", "massive_ticker_types",
                 "massive_spy_dividends", "massive_overview_GOOGL", "split_raw_vs_adjusted"):
        assert res[name].status == "PASS", (name, res[name])
    assert res["massive_dividends"].detail["truncated"] is True
    assert all(KEY.reveal() not in url for url, _ in calls)
    assert all(h.get("Authorization") == f"Bearer {KEY.reveal()}" for _, h in calls)


def test_tickers_history_probe_records_classification(tmp_path):
    res, _ = run_massive(tmp_path)
    probe = res["massive_tickers_history_window_probe"]
    assert probe.code == "HISTORY_WINDOW_EXCEEDED"


def test_unexpected_shape_is_isolated_as_script_error(tmp_path):
    overrides = {"/grouped/locale/us/market/stocks/2026-11-27?adjusted=false":
                 (200, j({"status": "OK", "results": [{"no_ticker_field": 1}]}))}
    res, _ = run_massive(tmp_path, overrides)
    assert res["massive_grouped_daily_raw"].code == "SCRIPT_ERROR"
    assert res["massive_ticker_types"].status == "PASS"  # later checks still ran


def test_completeness_blocked_when_upstream_failed(tmp_path):
    overrides = {"/v3/reference/tickers?market=stocks&type=CS": (500, "")}
    res, _ = run_massive(tmp_path, overrides)
    assert res["massive_tickers_cs_paginated"].status == "FAIL"
    comp = res["completeness_cs_vs_grouped"]
    assert comp.status == "BLOCKED" and comp.code == "UPSTREAM_FAILED"


def test_429_then_success_recovers(tmp_path):
    overrides = {"/v3/reference/tickers/types": [(429, ""), (200, j({"results": [{"code": "CS"}]}))]}
    calls = []
    results = check_massive(KEY, tmp_path, transport=fake_transport(massive_routes(overrides), calls),
                            now_utc=lambda: NOW, min_interval_s=0, sleep=lambda s: None)
    types = by_name(results)["massive_ticker_types"]
    assert types.status == "PASS" and types.detail["attempts"] == 2


def test_failure_detail_includes_redacted_vendor_message(tmp_path):
    overrides = {"/v3/reference/tickers/types": (403, j({"status": "NOT_AUTHORIZED",
                                                          "message": f"key {KEY.reveal()} not entitled"}))}
    res, _ = run_massive(tmp_path, overrides)
    types = res["massive_ticker_types"]
    assert types.status == "FAIL" and "not entitled" in types.detail["vendor_message"]
    assert KEY.reveal() not in types.detail["vendor_message"]


def test_alpha_vantage_quota_notice_not_retried(tmp_path):
    calls = []
    routes = {"alphavantage.co": (200, j({"Information": "standard API rate limit is 25 requests per day"}))}
    result = check_alpha_vantage(AV, tmp_path, transport=fake_transport(routes, calls), now_utc=lambda: NOW)
    assert result.status == "FAIL" and result.code == "RATE_LIMITED"
    assert len(calls) == 1
    assert AV.reveal() not in json.dumps(result.detail)


def test_alpha_vantage_csv_rows_counted(tmp_path):
    routes = {"alphavantage.co": (200, "symbol,name,reportDate\nAAPL,Apple,2027-01-29\nIBM,IBM,2027-01-21\n")}
    result = check_alpha_vantage(AV, tmp_path, transport=fake_transport(routes, []), now_utc=lambda: NOW)
    assert result.status == "PASS" and result.detail["rows"] == 2


def test_sec_checks_both_issuers_and_send_user_agent(tmp_path):
    calls = []
    sub = j({"filings": {"recent": {"form": ["8-K", "10-K"], "acceptanceDateTime": ["x", "2025-10-31T10:01:26.000Z"],
                                    "filingDate": ["a", "2025-10-31"], "accessionNumber": ["1", "2"]}}})
    routes = {"/submissions/": (200, sub),
              "/companyfacts/CIK0000320193": (200, j({"facts": {"dei": {"EntityCommonStockSharesOutstanding": {}}}})),
              "/companyfacts/CIK0001652044": (200, j({"facts": {"dei": {}}}))}
    res = by_name(check_sec(UA, tmp_path, transport=fake_transport(routes, calls), now_utc=lambda: NOW, min_interval_s=0))
    assert res["sec_submissions_AAPL"].status == "PASS"
    assert res["sec_submissions_GOOGL"].status == "PASS"
    assert res["sec_companyfacts_GOOGL"].detail["has_dei_EntityCommonStockSharesOutstanding"] is False
    assert all(h.get("User-Agent") == UA.reveal() for _, h in calls)


def test_sec_submissions_without_10k_is_isolated(tmp_path):
    routes = {"/submissions/": (200, j({"filings": {"recent": {"form": ["8-K"], "acceptanceDateTime": ["x"],
                                                               "filingDate": ["a"], "accessionNumber": ["1"]}}})),
              "/companyfacts/": (200, j({"facts": {"dei": {}}}))}
    res = by_name(check_sec(UA, tmp_path, transport=fake_transport(routes, []), now_utc=lambda: NOW, min_interval_s=0))
    assert res["sec_submissions_AAPL"].code == "SCRIPT_ERROR"
    assert res["sec_companyfacts_AAPL"].status == "PASS"


def _zip(text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("ME_Breakpoints.csv", text)
    return buf.getvalue()


def test_french_bad_payload_is_isolated(tmp_path):
    result = check_french(tmp_path, fetch_bytes=lambda url: (200, b"<html>not a zip</html>"), now_utc=lambda: NOW)
    assert result.status == "FAIL" and result.code == "SCRIPT_ERROR"


def test_french_archive_has_metadata(tmp_path):
    payload = _zip("202609,  1070,  233.26,  437.59,  773.89, 1085.76\n")
    result = check_french(tmp_path, fetch_bytes=lambda url: (200, payload), now_utc=lambda: NOW)
    assert result.status == "PASS" and result.detail["month"] == "202609"
    meta = json.loads((tmp_path / "french_ME_Breakpoints_CSV.meta.json").read_text())
    assert meta["retrieved_at"] == NOW.isoformat() and meta["url"].endswith("ME_Breakpoints_CSV.zip")


def test_run_all_without_credentials_makes_no_vendor_calls(tmp_path):
    report, results = run_all(tmp_path, keys={}, fetch_bytes=lambda url: (200, _zip("202609,1,2,3,4,5\n")),
                              transport=lambda url, headers: (_ for _ in ()).throw(AssertionError("network")),
                              now_utc=lambda: NOW)
    names = by_name(results)
    assert names["massive_all_checks"].status == "BLOCKED"
    assert "Overall: **INCOMPLETE**" in report
