"""VendorClient: rate spacing, 429 backoff, DI-8 classification, DI-5 archiving, DI-9 redaction.

All tests use an in-memory fake transport (no network).
"""

import gzip
import json
from datetime import date, datetime, timezone

from stockwatch.credentials import Secret
from stockwatch.sources.errors import VendorError
from stockwatch.sources.http import VendorClient

KEY = Secret("sk_live_ABC123xyz")
NOW = datetime(2026, 11, 1, 17, 0, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self):
        self.t = 1000.0
        self.slept = []

    def monotonic(self):
        return self.t

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.t += seconds


def make_client(responses, tmp_path, *, interval=12.5, archive=True):
    calls = []
    queue = list(responses)

    def transport(url, headers):
        calls.append((url, dict(headers)))
        item = queue.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    clock = FakeClock()
    client = VendorClient(
        transport=transport,
        archive_dir=tmp_path / "archive" if archive else None,
        secrets=(KEY,),
        auth_header=("Authorization", f"Bearer {KEY.reveal()}"),
        min_interval_s=interval,
        history_days=730,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
        now_utc=lambda: NOW,
        max_retries=2,
    )
    return client, calls, clock


def ok(results):
    return 200, json.dumps({"status": "OK", "results": results})


def test_success_returns_no_error_and_sends_auth_header(tmp_path):
    client, calls, _ = make_client([ok([{"T": "AAPL"}])], tmp_path)
    resp = client.get("https://api.massive.com/v3/reference/tickers?type=CS", label="tickers_p1")
    assert resp.error is None and resp.status == 200
    assert calls[0][1]["Authorization"] == f"Bearer {KEY.reveal()}"
    assert KEY.reveal() not in calls[0][0]


def test_archive_written_with_retrieved_at_and_redacted_url(tmp_path):
    client, _, _ = make_client([ok([{"T": "AAPL"}])], tmp_path)
    client.get(f"https://api.massive.com/x?apiKey={KEY.reveal()}", label="x")
    path = tmp_path / "archive" / "x.json.gz"
    record = json.loads(gzip.decompress(path.read_bytes()))
    assert record["retrieved_at"] == NOW.isoformat()
    assert KEY.reveal() not in record["url"]
    assert record["status"] == 200
    assert KEY.reveal() not in path.read_bytes().decode("latin-1")


def test_secret_in_response_body_redacted_in_archive(tmp_path):
    body = json.dumps({"results": [], "next_url": f"https://api.massive.com/x?cursor=1&apiKey={KEY.reveal()}"})
    client, _, _ = make_client([(200, body)], tmp_path)
    client.get("https://api.massive.com/x", label="y")
    raw = gzip.decompress((tmp_path / "archive" / "y.json.gz").read_bytes()).decode()
    assert KEY.reveal() not in raw


def test_rate_spacing_sleeps_min_interval(tmp_path):
    client, _, clock = make_client([ok([1]), ok([2])], tmp_path)
    client.get("https://api.massive.com/a", label="a")
    client.get("https://api.massive.com/b", label="b")
    assert clock.slept == [12.5]


def test_429_retries_with_recorded_backoff(tmp_path):
    client, calls, clock = make_client([(429, ""), ok([1])], tmp_path, interval=0)
    resp = client.get("https://api.massive.com/a", label="a")
    assert resp.error is None
    assert resp.attempts == 2
    assert resp.backoffs == (12.5,)
    assert len(calls) == 2


def test_429_exhausted_reports_rate_limited(tmp_path):
    client, _, _ = make_client([(429, ""), (429, ""), (429, "")], tmp_path, interval=0)
    resp = client.get("https://api.massive.com/a", label="a")
    assert resp.error is VendorError.RATE_LIMITED
    assert resp.attempts == 3


def test_transport_exception_is_provider_error_and_redacted(tmp_path):
    client, _, _ = make_client([TimeoutError(f"timed out for apiKey={KEY.reveal()}")], tmp_path)
    resp = client.get("https://api.massive.com/a", label="a")
    assert resp.error is VendorError.PROVIDER_ERROR
    assert KEY.reveal() not in (resp.exc or "")


def test_403_for_recent_session_classified_not_yet_available(tmp_path):
    client, _, _ = make_client([(403, json.dumps({"status": "NOT_AUTHORIZED"}))], tmp_path)
    resp = client.get("https://api.massive.com/v2/aggs/grouped/locale/us/market/stocks/2026-11-01",
                      label="g", requested_date=date(2026, 11, 1))
    assert resp.error is VendorError.NOT_YET_AVAILABLE


def test_json_helper_parses_body(tmp_path):
    client, _, _ = make_client([ok([{"T": "AAPL"}])], tmp_path)
    resp = client.get("https://api.massive.com/a", label="a")
    assert resp.json()["results"][0]["T"] == "AAPL"


def test_result_count_callback_failure_is_provider_error(tmp_path):
    client, _, _ = make_client([(200, "symbol,name\n")], tmp_path)

    def broken(_body):
        raise ValueError("unexpected format")

    resp = client.get("https://api.massive.com/a", label="a", result_count=broken)
    assert resp.error is VendorError.PROVIDER_ERROR
    assert "ValueError" in (resp.exc or "")


def test_no_retry_when_max_retries_zero(tmp_path):
    client, calls, _ = make_client([(429, "")], tmp_path, interval=0)
    client._max_retries = 0
    resp = client.get("https://api.massive.com/a", label="a")
    assert resp.error is VendorError.RATE_LIMITED and len(calls) == 1


def test_archive_never_overwrites_same_label(tmp_path):
    client, _, _ = make_client([ok([1]), ok([2])], tmp_path, interval=0)
    client.get("https://api.massive.com/a", label="same")
    client.get("https://api.massive.com/a", label="same")
    files = sorted(p.name for p in (tmp_path / "archive").iterdir())
    assert files == ["same-2.json.gz", "same.json.gz"]
