"""Smoke-test checks with injectable transports (plan task T0.3).

Each check returns ``CheckResult`` rows and never raises: unexpected response shapes become
``FAIL / SCRIPT_ERROR`` rows (with redacted exception text) so a partial run still produces a
report. ``scripts/smoke_test.py`` wires these to the real network; tests drive them offline.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from stockwatch.credentials import Secret, redact
from stockwatch.smoke import CheckResult, completeness, latest_french_breakpoint, render_report, split_consistency
from stockwatch.sources.errors import VendorError
from stockwatch.sources.http import Response, Transport, VendorClient, urllib_transport

ET = ZoneInfo("America/New_York")
MASSIVE = "https://api.massive.com"
FRENCH_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/ME_Breakpoints_CSV.zip"
BASIC_HISTORY_DAYS = 730
FetchBytes = Callable[[str], tuple[int, bytes]]
Now = Callable[[], datetime]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def urllib_fetch_bytes(url: str) -> tuple[int, bytes]:
    with urllib.request.urlopen(url, timeout=60) as resp:
        return resp.status, resp.read()


def _guard(name: str, fn: Callable[[], CheckResult], secrets: tuple[Secret, ...]) -> CheckResult:
    try:
        return fn()
    except Exception as exc:  # isolate one check; keep the run alive
        return CheckResult(name, "FAIL", "SCRIPT_ERROR", None, None,
                           {"exc": redact(f"{type(exc).__name__}: {exc}", *secrets)[:300]})


def _vendor_message(resp: Response) -> str:
    try:
        payload = json.loads(resp.body)
    except (json.JSONDecodeError, TypeError):
        return resp.body[:200]
    if isinstance(payload, dict):
        parts = [str(payload.get(k)) for k in ("message", "error", "Information", "Note", "Error Message", "status")
                 if payload.get(k)]
        return " | ".join(parts)[:200]
    return ""


def _result(name: str, resp: Response, ok: bool, detail: dict) -> CheckResult:
    detail = dict(detail)
    if resp.attempts > 1:
        detail["attempts"] = resp.attempts
    if not ok:
        detail["vendor_message"] = _vendor_message(resp)
    return CheckResult(name, "PASS" if ok else "FAIL", resp.error.value if resp.error else None,
                       resp.status, resp.retrieved_at.isoformat(), detail)


def _results(resp: Response) -> list:
    return resp.json().get("results", []) if resp.error is None else []


def _prev_weekday(day: date) -> date:
    day -= timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def check_french(archive: Path, *, fetch_bytes: FetchBytes = urllib_fetch_bytes, now_utc: Now = _utcnow) -> CheckResult:
    def run() -> CheckResult:
        retrieved = now_utc()
        status, payload = fetch_bytes(FRENCH_URL)
        archive.mkdir(parents=True, exist_ok=True)
        (archive / "french_ME_Breakpoints_CSV.zip").write_bytes(payload)
        (archive / "french_ME_Breakpoints_CSV.meta.json").write_text(
            json.dumps({"url": FRENCH_URL, "retrieved_at": retrieved.isoformat(), "status": status}, sort_keys=True))
        return CheckResult("french_me_breakpoints", "PASS", None, status, retrieved.isoformat(),
                           latest_french_breakpoint(payload))

    return _guard("french_me_breakpoints", run, ())


def check_massive(key: Secret, archive: Path, *, transport: Transport | None = None, now_utc: Now = _utcnow,
                  min_interval_s: float = 12.5, sleep: Callable[[float], None] = time.sleep) -> list[CheckResult]:
    secrets = (key,)
    client = VendorClient(transport=transport or urllib_transport(), archive_dir=archive, secrets=secrets,
                          history_days=BASIC_HISTORY_DAYS, auth_header=("Authorization", f"Bearer {key.reveal()}"),
                          min_interval_s=min_interval_s, sleep=sleep, now_utc=now_utc)
    now_et = now_utc().astimezone(ET)
    st: dict = {"session": _prev_weekday(now_et.date()), "symbols": None, "tickers": None, "splits": []}
    grouped = f"{MASSIVE}/v2/aggs/grouped/locale/us/market/stocks"
    out: list[CheckResult] = []

    def raw_bars() -> CheckResult:
        resp = None
        for _ in range(5):  # step back over holidays (NO_DATA)
            resp = client.get(f"{grouped}/{st['session']}?adjusted=false", label=f"grouped_raw_{st['session']}",
                              requested_date=st["session"])
            if resp.error is not VendorError.NO_DATA:
                break
            st["session"] = _prev_weekday(st["session"])
        bars = _results(resp)
        symbols = {b["T"] for b in bars}
        if bars:
            st["symbols"] = symbols
        return _result("massive_grouped_daily_raw", resp, resp.error is None and len(bars) > 0,
                       {"session": st["session"].isoformat(), "bars": len(bars), "has_BRK.B": "BRK.B" in symbols})

    def adjusted_bars() -> CheckResult:
        resp = client.get(f"{grouped}/{st['session']}?adjusted=true", label=f"grouped_adj_{st['session']}",
                          requested_date=st["session"])
        bars = _results(resp)
        return _result("massive_grouped_daily_adjusted", resp, resp.error is None and len(bars) > 0, {"bars": len(bars)})

    def old_date_probe() -> CheckResult:
        old = st["session"] - timedelta(days=3 * 365)
        while old.weekday() >= 5:
            old -= timedelta(days=1)
        resp = client.get(f"{grouped}/{old}?adjusted=false", label=f"grouped_old_{old}", requested_date=old)
        return _result("massive_history_window_probe", resp, resp.error is VendorError.HISTORY_WINDOW_EXCEEDED,
                       {"requested": old.isoformat(), "expected": "HISTORY_WINDOW_EXCEEDED"})

    def today_probe() -> CheckResult:
        today = now_et.date()
        resp = client.get(f"{grouped}/{today}?adjusted=false", label=f"grouped_today_{today}", requested_date=today)
        ok = resp.error in (VendorError.NOT_YET_AVAILABLE, VendorError.NO_DATA)
        return _result("massive_not_yet_available_probe", resp, ok,
                       {"requested": today.isoformat(), "expected": "NOT_YET_AVAILABLE or NO_DATA (non-session)"})

    def tickers() -> CheckResult:
        rows, pages, last = [], 0, None
        url = f"{MASSIVE}/v3/reference/tickers?market=stocks&type=CS&active=true&date={st['session']}&limit=1000"
        while url and pages < 40:
            pages += 1
            last = client.get(url, label=f"tickers_cs_{st['session']}_p{pages}")
            if last.error is VendorError.NO_DATA and pages > 1:
                url = None  # empty final page ends traversal
                break
            if last.error is not None:
                break
            payload = last.json()
            rows += payload.get("results", [])
            url = payload.get("next_url")
        ok = last is not None and (last.error is None or (last.error is VendorError.NO_DATA and pages > 1)) and not url
        if ok:
            st["tickers"] = rows
        by_exchange: dict[str, int] = {}
        for t in rows:
            ex = t.get("primary_exchange", "?")
            by_exchange[ex] = by_exchange.get(ex, 0) + 1
        figi = sum(1 for t in rows if t.get("share_class_figi"))
        return _result("massive_tickers_cs_paginated", last, ok, {
            "pages": pages, "tickers": len(rows), "complete_traversal": not url,
            "share_class_figi_pct": round(100 * figi / len(rows), 1) if rows else None,
            "by_primary_exchange": json.dumps(dict(sorted(by_exchange.items())))})

    def tickers_history_probe() -> CheckResult:
        old = st["session"] - timedelta(days=3 * 365)
        resp = client.get(f"{MASSIVE}/v3/reference/tickers?market=stocks&type=CS&active=true&date={old}&limit=10",
                          label=f"tickers_cs_old_{old}", requested_date=old)
        informative = resp.error in (None, VendorError.HISTORY_WINDOW_EXCEEDED, VendorError.ENTITLEMENT_ERROR,
                                     VendorError.NO_DATA)
        return _result("massive_tickers_history_window_probe", resp, informative,
                       {"requested": old.isoformat(), "returned": len(_results(resp)),
                        "note": "resolves DATA_FEASIBILITY UNVERIFIED item: date-filtered tickers older than 2 years"})

    def completeness_check() -> CheckResult:
        if st["tickers"] is None or st["symbols"] is None:
            return CheckResult("completeness_cs_vs_grouped", "BLOCKED", "UPSTREAM_FAILED", None, None,
                               {"tickers_ok": st["tickers"] is not None, "grouped_ok": st["symbols"] is not None})
        comp = completeness(st["tickers"], st["symbols"])
        ok = comp["ratio"] is not None and comp["ratio"] >= 0.98
        return CheckResult("completeness_cs_vs_grouped", "PASS" if ok else "FAIL", None if ok else "BELOW_98PCT",
                           None, None, comp)

    def ticker_types() -> CheckResult:
        resp = client.get(f"{MASSIVE}/v3/reference/tickers/types?asset_class=stocks", label="ticker_types")
        codes = sorted(r.get("code") for r in _results(resp))
        return _result("massive_ticker_types", resp, resp.error is None and "CS" in codes, {"codes": ",".join(codes)})

    start = st["session"] - timedelta(days=30)

    def splits() -> CheckResult:
        resp = client.get(f"{MASSIVE}/stocks/v1/splits?execution_date.gte={start}&execution_date.lte={st['session']}"
                          f"&limit=5000", label="splits_30d")
        st["splits"] = _results(resp)
        truncated = bool(resp.json().get("next_url")) if resp.error is None else False
        return _result("massive_splits", resp, resp.error in (None, VendorError.NO_DATA),
                       {"rows": len(st["splits"]), "truncated": truncated})

    def dividends() -> CheckResult:
        resp = client.get(f"{MASSIVE}/stocks/v1/dividends?ex_dividend_date.gte={start}"
                          f"&ex_dividend_date.lte={st['session']}&limit=5000", label="dividends_30d")
        truncated = bool(resp.json().get("next_url")) if resp.error is None else False
        return _result("massive_dividends", resp, resp.error is None,
                       {"rows": len(_results(resp)), "truncated": truncated})

    def spy_dividends() -> CheckResult:
        resp = client.get(f"{MASSIVE}/stocks/v1/dividends?ticker=SPY&ex_dividend_date.gte="
                          f"{st['session'] - timedelta(days=400)}&limit=100", label="dividends_spy")
        rows = _results(resp)
        return _result("massive_spy_dividends", resp, resp.error is None and len(rows) >= 3,
                       {"rows": len(rows), "fields": ",".join(sorted(rows[0])) if rows else ""})

    def overview(sym: str) -> Callable[[], CheckResult]:
        def run() -> CheckResult:
            resp = client.get(f"{MASSIVE}/v3/reference/tickers/{sym}?date={st['session']}", label=f"overview_{sym}")
            res = resp.json().get("results", {}) if resp.error is None else {}
            return _result(f"massive_overview_{sym}", resp,
                           resp.error is None and bool(res.get("share_class_shares_outstanding")),
                           {"share_class_shares_outstanding": res.get("share_class_shares_outstanding"),
                            "weighted_shares_outstanding": res.get("weighted_shares_outstanding"),
                            "share_class_figi": res.get("share_class_figi")})
        return run

    def split_check() -> CheckResult:
        cs = {t["ticker"] for t in (st["tickers"] or [])}
        candidates = [s for s in st["splits"] if s.get("ticker") in cs and s.get("split_from") and s.get("split_to")]
        if not candidates:
            return CheckResult("split_raw_vs_adjusted", "BLOCKED", "NO_RECENT_CS_SPLIT", None, None, {})
        s = candidates[0]
        ex = date.fromisoformat(s["execution_date"])
        rng = f"{ex - timedelta(days=10)}/{ex + timedelta(days=5)}"
        series = {}
        for adjusted in ("false", "true"):
            resp = client.get(f"{MASSIVE}/v2/aggs/ticker/{s['ticker']}/range/1/day/{rng}?adjusted={adjusted}",
                              label=f"aggs_{s['ticker']}_{adjusted}")
            series[adjusted] = {datetime.fromtimestamp(b["t"] / 1000, ET).date(): b["c"] for b in _results(resp)}
        check = split_consistency(series["false"], series["true"], split_date=ex,
                                  split_from=float(s["split_from"]), split_to=float(s["split_to"]))
        return CheckResult("split_raw_vs_adjusted", "PASS" if check["consistent"] else "FAIL", None, None, None,
                           {"ticker": s["ticker"], "execution_date": s["execution_date"],
                            "split_from": s["split_from"], "split_to": s["split_to"], **check})

    steps = [("massive_grouped_daily_raw", raw_bars), ("massive_grouped_daily_adjusted", adjusted_bars),
             ("massive_history_window_probe", old_date_probe), ("massive_not_yet_available_probe", today_probe),
             ("massive_tickers_cs_paginated", tickers), ("massive_tickers_history_window_probe", tickers_history_probe),
             ("completeness_cs_vs_grouped", completeness_check), ("massive_ticker_types", ticker_types),
             ("massive_splits", splits), ("massive_dividends", dividends), ("massive_spy_dividends", spy_dividends),
             ("massive_overview_GOOGL", overview("GOOGL")), ("massive_overview_GOOG", overview("GOOG")),
             ("split_raw_vs_adjusted", split_check)]
    for name, fn in steps:
        out.append(_guard(name, fn, secrets))
    return out


def check_sec(user_agent: Secret, archive: Path, *, transport: Transport | None = None,
              now_utc: Now = _utcnow, min_interval_s: float = 0.2) -> list[CheckResult]:
    client = VendorClient(transport=transport or urllib_transport(), archive_dir=archive, secrets=(),
                          history_days=10**6, extra_headers={"User-Agent": user_agent.reveal()},
                          min_interval_s=min_interval_s, now_utc=now_utc)
    issuers = (("0000320193", "AAPL"), ("0001652044", "GOOGL"))
    out: list[CheckResult] = []

    def submissions(cik: str, name: str) -> Callable[[], CheckResult]:
        def run() -> CheckResult:
            resp = client.get(f"https://data.sec.gov/submissions/CIK{cik}.json", label=f"sec_submissions_{name}")
            detail = {}
            if resp.error is None:
                recent = resp.json()["filings"]["recent"]
                idx = recent["form"].index("10-K")
                detail = {"latest_10K_acceptanceDateTime": recent["acceptanceDateTime"][idx],
                          "filingDate": recent["filingDate"][idx], "accession": recent["accessionNumber"][idx]}
            ok = resp.error is None and str(detail.get("latest_10K_acceptanceDateTime", "")).endswith("Z")
            return _result(f"sec_submissions_{name}", resp, ok, detail)
        return run

    def companyfacts(cik: str, name: str) -> Callable[[], CheckResult]:
        def run() -> CheckResult:
            resp = client.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", label=f"sec_companyfacts_{name}")
            has = "EntityCommonStockSharesOutstanding" in resp.json().get("facts", {}).get("dei", {}) \
                if resp.error is None else None
            return _result(f"sec_companyfacts_{name}", resp, resp.error is None,
                           {"has_dei_EntityCommonStockSharesOutstanding": has})
        return run

    for cik, name in issuers:
        out.append(_guard(f"sec_submissions_{name}", submissions(cik, name), ()))
        out.append(_guard(f"sec_companyfacts_{name}", companyfacts(cik, name), ()))
    return out


def check_alpha_vantage(key: Secret, archive: Path, *, transport: Transport | None = None,
                        now_utc: Now = _utcnow) -> CheckResult:
    # max_retries=0: the free 25/day quota cannot be recovered by retrying.
    client = VendorClient(transport=transport or urllib_transport(), archive_dir=archive, secrets=(key,),
                          history_days=10**6, max_retries=0, now_utc=now_utc)
    url = "https://www.alphavantage.co/query?" + urllib.parse.urlencode(
        {"function": "EARNINGS_CALENDAR", "horizon": "3month", "apikey": key.reveal()})

    def rows(body: str) -> int | None:
        if body.lstrip().startswith("{"):
            return None  # JSON notice (rate limit / bad key), not CSV: let classify inspect it
        return max(0, len([ln for ln in body.splitlines() if ln.strip()]) - 1)

    def run() -> CheckResult:
        resp = client.get(url, label="av_earnings_calendar_3month", result_count=rows)
        count = (rows(resp.body) or 0) if resp.error is None else 0
        return _result("alpha_vantage_earnings_calendar", resp, resp.error is None and count > 0, {"rows": count})

    return _guard("alpha_vantage_earnings_calendar", run, (key,))


def _blocked(name: str, env_name: str) -> CheckResult:
    return CheckResult(name, "BLOCKED", VendorError.AUTH_ERROR.value, None, None, {"reason": f"{env_name} not set"})


def run_all(archive: Path, *, keys: Mapping[str, Secret], fetch_bytes: FetchBytes = urllib_fetch_bytes,
            transport: Transport | None = None, now_utc: Now = _utcnow,
            min_interval_s: float = 12.5) -> tuple[str, list[CheckResult]]:
    run_at = now_utc()
    results = [check_french(archive, fetch_bytes=fetch_bytes, now_utc=now_utc)]
    massive, sec, av = keys.get("MASSIVE_API_KEY"), keys.get("SEC_USER_AGENT"), keys.get("ALPHAVANTAGE_API_KEY")
    results += (check_massive(massive, archive, transport=transport, now_utc=now_utc, min_interval_s=min_interval_s)
                if massive else [_blocked("massive_all_checks", "MASSIVE_API_KEY")])
    results += check_sec(sec, archive, transport=transport, now_utc=now_utc) if sec else \
        [_blocked("sec_all_checks", "SEC_USER_AGENT")]
    results.append(check_alpha_vantage(av, archive, transport=transport, now_utc=now_utc) if av else
                   _blocked("alpha_vantage_earnings_calendar", "ALPHAVANTAGE_API_KEY"))
    secrets = tuple(s for s in (massive, av, sec) if s)
    return redact(render_report(results, run_at=run_at.isoformat()), *secrets), results
