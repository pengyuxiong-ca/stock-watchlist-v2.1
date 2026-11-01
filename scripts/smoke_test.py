"""Authenticated data-source smoke test (plan task T0.3). Run manually:

    uv run python scripts/smoke_test.py

Credentials come from env vars or the gitignored .env (MASSIVE_API_KEY, ALPHAVANTAGE_API_KEY,
SEC_USER_AGENT). Missing credentials mark the related checks BLOCKED (AUTH_ERROR) without any
network call. Raw responses are archived (keys redacted) under archive/smoke/<date>/; the summary
is written to docs/SMOKE_TEST_<date>.md. This is an operational check, not investment performance.
"""

from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from stockwatch.credentials import MissingCredentialError, Secret, load_api_key, redact
from stockwatch.smoke import CheckResult, completeness, latest_french_breakpoint, render_report, split_consistency
from stockwatch.sources.errors import VendorError
from stockwatch.sources.http import Response, VendorClient, urllib_transport

ROOT = Path(__file__).resolve().parents[1]
ET = ZoneInfo("America/New_York")
MASSIVE = "https://api.massive.com"
FRENCH_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/ME_Breakpoints_CSV.zip"
BASIC_HISTORY_DAYS = 730


def _key(name: str) -> Secret | None:
    try:
        return load_api_key(name, dotenv_path=ROOT / ".env")
    except MissingCredentialError:
        return None


def _blocked(name: str, env_name: str) -> CheckResult:
    return CheckResult(name, "BLOCKED", VendorError.AUTH_ERROR.value, None, None, {"reason": f"{env_name} not set"})


def _result(name: str, resp: Response, ok: bool, detail: dict, expect: str | None = None) -> CheckResult:
    status = "PASS" if ok else "FAIL"
    code = resp.error.value if resp.error else expect
    return CheckResult(name, status, code, resp.status, resp.retrieved_at.isoformat(),
                       {**detail, "attempts": resp.attempts} if resp.attempts > 1 else detail)


def _last_completed_weekday(now_et: datetime) -> date:
    day = now_et.date() - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def check_french(archive: Path) -> CheckResult:
    retrieved = datetime.now(timezone.utc)
    try:
        with urllib.request.urlopen(FRENCH_URL, timeout=60) as resp:
            status, payload = resp.status, resp.read()
    except Exception as exc:
        return CheckResult("french_me_breakpoints", "FAIL", VendorError.PROVIDER_ERROR.value, None,
                           retrieved.isoformat(), {"exc": type(exc).__name__})
    archive.mkdir(parents=True, exist_ok=True)
    (archive / "french_ME_Breakpoints_CSV.zip").write_bytes(payload)
    detail = latest_french_breakpoint(payload)
    return CheckResult("french_me_breakpoints", "PASS", None, status, retrieved.isoformat(), detail)


def check_massive(key: Secret, archive: Path) -> list[CheckResult]:
    client = VendorClient(transport=urllib_transport(), archive_dir=archive, secrets=(key,),
                          history_days=BASIC_HISTORY_DAYS, auth_header=("Authorization", f"Bearer {key.reveal()}"),
                          min_interval_s=12.5)
    now_et = datetime.now(ET)
    out: list[CheckResult] = []

    # 1. Grouped daily for the most recent completed weekday (step back over holidays / NO_DATA).
    session, raw = _last_completed_weekday(now_et), None
    for _ in range(5):
        raw = client.get(f"{MASSIVE}/v2/aggs/grouped/locale/us/market/stocks/{session}?adjusted=false",
                         label=f"grouped_raw_{session}", requested_date=session)
        if raw.error is not VendorError.NO_DATA:
            break
        session -= timedelta(days=1)
        while session.weekday() >= 5:
            session -= timedelta(days=1)
    bars = raw.json().get("results", []) if raw.error is None else []
    symbols = {b["T"] for b in bars}
    out.append(_result("massive_grouped_daily_raw", raw, raw.error is None,
                       {"session": session.isoformat(), "bars": len(bars), "has_BRK.B": "BRK.B" in symbols}))
    adj = client.get(f"{MASSIVE}/v2/aggs/grouped/locale/us/market/stocks/{session}?adjusted=true",
                     label=f"grouped_adj_{session}", requested_date=session)
    out.append(_result("massive_grouped_daily_adjusted", adj, adj.error is None,
                       {"bars": len(adj.json().get("results", [])) if adj.error is None else 0}))

    # 2. Expected-error probes: beyond the 2-year window, and the current (incomplete) date.
    old = session - timedelta(days=3 * 365)
    while old.weekday() >= 5:
        old -= timedelta(days=1)
    probe = client.get(f"{MASSIVE}/v2/aggs/grouped/locale/us/market/stocks/{old}?adjusted=false",
                       label=f"grouped_old_{old}", requested_date=old)
    out.append(_result("massive_history_window_probe", probe, probe.error is VendorError.HISTORY_WINDOW_EXCEEDED,
                       {"requested": old.isoformat(), "expected": "HISTORY_WINDOW_EXCEEDED"}))
    today = now_et.date()
    probe = client.get(f"{MASSIVE}/v2/aggs/grouped/locale/us/market/stocks/{today}?adjusted=false",
                       label=f"grouped_today_{today}", requested_date=today)
    out.append(_result("massive_not_yet_available_probe", probe,
                       probe.error in (VendorError.NOT_YET_AVAILABLE, VendorError.NO_DATA),
                       {"requested": today.isoformat(), "expected": "NOT_YET_AVAILABLE or NO_DATA (non-session)"}))

    # 3. CS ticker reference for the session, all pages.
    tickers, pages, url, page_errors = [], 0, (
        f"{MASSIVE}/v3/reference/tickers?market=stocks&type=CS&active=true&date={session}&limit=1000"), []
    while url and pages < 40:
        pages += 1
        resp = client.get(url, label=f"tickers_cs_{session}_p{pages}")
        if resp.error is not None:
            page_errors.append(resp.error.value)
            break
        payload = resp.json()
        tickers += payload.get("results", [])
        url = payload.get("next_url")
    by_exchange: dict[str, int] = {}
    for t in tickers:
        by_exchange[t.get("primary_exchange", "?")] = by_exchange.get(t.get("primary_exchange", "?"), 0) + 1
    figi = sum(1 for t in tickers if t.get("share_class_figi"))
    out.append(CheckResult("massive_tickers_cs_paginated", "PASS" if not page_errors and not url else "FAIL",
                           page_errors[0] if page_errors else None, 200 if not page_errors else None,
                           datetime.now(timezone.utc).isoformat(),
                           {"pages": pages, "tickers": len(tickers), "complete_traversal": not url,
                            "share_class_figi_pct": round(100 * figi / len(tickers), 1) if tickers else None,
                            "by_primary_exchange": json.dumps(dict(sorted(by_exchange.items())))}))

    # 4. Completeness: base-exchange CS tickers vs grouped bars.
    comp = completeness(tickers, symbols)
    out.append(CheckResult("completeness_cs_vs_grouped", "PASS" if comp["ratio"] and comp["ratio"] >= 0.98 else "FAIL",
                           None if comp["ratio"] and comp["ratio"] >= 0.98 else "BELOW_98PCT", None, None,
                           {k: v for k, v in comp.items()}))

    # 5. Ticker types.
    types = client.get(f"{MASSIVE}/v3/reference/tickers/types?asset_class=stocks", label="ticker_types")
    codes = sorted(r.get("code") for r in types.json().get("results", [])) if types.error is None else []
    out.append(_result("massive_ticker_types", types, types.error is None and "CS" in codes, {"codes": ",".join(codes)}))

    # 6. Splits and dividends (last 30 days), SPY dividends (~13 months).
    start = session - timedelta(days=30)
    splits = client.get(f"{MASSIVE}/stocks/v1/splits?execution_date.gte={start}&execution_date.lte={session}&limit=5000",
                        label="splits_30d")
    split_rows = splits.json().get("results", []) if splits.error is None else []
    out.append(_result("massive_splits", splits, splits.error in (None, VendorError.NO_DATA), {"rows": len(split_rows)}))
    divs = client.get(f"{MASSIVE}/stocks/v1/dividends?ex_dividend_date.gte={start}&ex_dividend_date.lte={session}&limit=5000",
                      label="dividends_30d")
    out.append(_result("massive_dividends", divs, divs.error is None,
                       {"rows": len(divs.json().get("results", [])) if divs.error is None else 0}))
    spy = client.get(f"{MASSIVE}/stocks/v1/dividends?ticker=SPY&ex_dividend_date.gte={session - timedelta(days=400)}&limit=100",
                     label="dividends_spy")
    spy_rows = spy.json().get("results", []) if spy.error is None else []
    out.append(_result("massive_spy_dividends", spy, spy.error is None and len(spy_rows) >= 3,
                       {"rows": len(spy_rows), "fields": ",".join(sorted(spy_rows[0])) if spy_rows else ""}))

    # 7. Multi-class share counts.
    for sym in ("GOOGL", "GOOG"):
        ov = client.get(f"{MASSIVE}/v3/reference/tickers/{sym}?date={session}", label=f"overview_{sym}")
        res = ov.json().get("results", {}) if ov.error is None else {}
        out.append(_result(f"massive_overview_{sym}", ov, ov.error is None and bool(res.get("share_class_shares_outstanding")),
                           {"share_class_shares_outstanding": res.get("share_class_shares_outstanding"),
                            "weighted_shares_outstanding": res.get("weighted_shares_outstanding"),
                            "share_class_figi": res.get("share_class_figi")}))

    # 8. Raw vs split-adjusted consistency on one recent split of a CS ticker.
    cs_symbols = {t["ticker"] for t in tickers}
    candidates = [s for s in split_rows if s.get("ticker") in cs_symbols and s.get("split_from") and s.get("split_to")]
    if candidates:
        s = candidates[0]
        ex = date.fromisoformat(s["execution_date"])
        rng = f"{ex - timedelta(days=10)}/{ex + timedelta(days=5)}"
        series = {}
        for adjusted in ("false", "true"):
            r = client.get(f"{MASSIVE}/v2/aggs/ticker/{s['ticker']}/range/1/day/{rng}?adjusted={adjusted}",
                           label=f"aggs_{s['ticker']}_{adjusted}")
            series[adjusted] = {
                datetime.fromtimestamp(b["t"] / 1000, ET).date(): b["c"] for b in r.json().get("results", [])
            } if r.error is None else {}
        check = split_consistency(series["false"], series["true"], split_date=ex,
                                  split_from=float(s["split_from"]), split_to=float(s["split_to"]))
        out.append(CheckResult("split_raw_vs_adjusted", "PASS" if check["consistent"] else "FAIL", None, None, None,
                               {"ticker": s["ticker"], "execution_date": s["execution_date"],
                                "split_from": s["split_from"], "split_to": s["split_to"], **check}))
    else:
        out.append(CheckResult("split_raw_vs_adjusted", "BLOCKED", "NO_RECENT_CS_SPLIT", None, None, {}))
    return out


def check_sec(user_agent: Secret, archive: Path) -> list[CheckResult]:
    client = VendorClient(transport=urllib_transport(), archive_dir=archive, secrets=(),
                          history_days=10**6, extra_headers={"User-Agent": user_agent.reveal()}, min_interval_s=0.2)
    out = []
    sub = client.get("https://data.sec.gov/submissions/CIK0000320193.json", label="sec_submissions_AAPL")
    detail = {}
    if sub.error is None:
        recent = sub.json()["filings"]["recent"]
        idx = recent["form"].index("10-K")
        detail = {"latest_10K_acceptanceDateTime": recent["acceptanceDateTime"][idx],
                  "filingDate": recent["filingDate"][idx], "accession": recent["accessionNumber"][idx]}
    out.append(_result("sec_submissions_acceptance_time", sub,
                       sub.error is None and str(detail.get("latest_10K_acceptanceDateTime", "")).endswith("Z"), detail))
    for cik, name in (("0000320193", "AAPL"), ("0001652044", "GOOGL")):
        cf = client.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", label=f"sec_companyfacts_{name}")
        has = None
        if cf.error is None:
            has = "EntityCommonStockSharesOutstanding" in cf.json().get("facts", {}).get("dei", {})
        out.append(_result(f"sec_companyfacts_{name}", cf, cf.error is None,
                           {"has_dei_EntityCommonStockSharesOutstanding": has}))
    return out


def check_alpha_vantage(key: Secret, archive: Path) -> CheckResult:
    client = VendorClient(transport=urllib_transport(), archive_dir=archive, secrets=(key,), history_days=10**6)
    url = "https://www.alphavantage.co/query?" + urllib.parse.urlencode(
        {"function": "EARNINGS_CALENDAR", "horizon": "3month", "apikey": key.reveal()})

    def rows(body: str) -> int | None:
        if body.lstrip().startswith("{"):
            return None  # JSON notice (rate limit / bad key), not CSV: let classify inspect it
        return max(0, len([ln for ln in body.splitlines() if ln.strip()]) - 1)

    resp = client.get(url, label="av_earnings_calendar_3month", result_count=rows)
    count = (rows(resp.body) or 0) if resp.error is None else 0
    return _result("alpha_vantage_earnings_calendar", resp, resp.error is None and count > 0, {"rows": count})


def main() -> int:
    run_at = datetime.now(timezone.utc)
    stamp = run_at.astimezone(ET).date().isoformat()
    archive = ROOT / "archive" / "smoke" / stamp
    results: list[CheckResult] = [check_french(archive)]

    massive = _key("MASSIVE_API_KEY")
    results += check_massive(massive, archive) if massive else [_blocked("massive_all_checks", "MASSIVE_API_KEY")]
    sec = _key("SEC_USER_AGENT")
    results += check_sec(sec, archive) if sec else [_blocked("sec_all_checks", "SEC_USER_AGENT")]
    av = _key("ALPHAVANTAGE_API_KEY")
    results.append(check_alpha_vantage(av, archive) if av else _blocked("alpha_vantage_earnings_calendar", "ALPHAVANTAGE_API_KEY"))

    secrets = tuple(s for s in (massive, av) if s)
    report = redact(render_report(results, run_at=run_at.isoformat()), *secrets)
    out = ROOT / "docs" / f"SMOKE_TEST_{stamp}.md"
    out.write_text(report)
    print(report)
    print(f"wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
