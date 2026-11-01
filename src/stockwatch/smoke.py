"""Pure logic for the authenticated data-source smoke test (plan task T0.3).

Network orchestration lives in ``scripts/smoke_test.py``; everything here is offline-testable.
"""

from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass, field
from datetime import date

BASE_EXCHANGES = ("XNYS", "XNAS", "XASE")  # NYSE, Nasdaq, NYSE American (MIC codes)


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str  # PASS | FAIL | BLOCKED
    code: str | None  # DI-8 code or a check-specific reason
    http_status: int | None
    retrieved_at: str | None
    detail: dict = field(default_factory=dict)


def completeness(tickers: list[dict], bar_symbols: set[str], base_exchanges=BASE_EXCHANGES) -> dict:
    expected = sorted({t["ticker"] for t in tickers if t.get("primary_exchange") in base_exchanges})
    with_bar = [t for t in expected if t in bar_symbols]
    missing = [t for t in expected if t not in bar_symbols]
    return {
        "expected": len(expected),
        "with_bar": len(with_bar),
        "missing_sample": missing[:25],
        "ratio": (len(with_bar) / len(expected)) if expected else None,
    }


def split_consistency(raw: dict[date, float], adj: dict[date, float], *, split_date: date,
                      split_from: float, split_to: float, tol: float = 0.01) -> dict:
    """Raw / split-adjusted close before the split date must equal split_to / split_from."""
    expected = split_to / split_from
    pre = sorted(d for d in raw if d < split_date and d in adj)
    if not pre:
        return {"consistent": False, "reason": "NO_PRE_SPLIT_OVERLAP", "expected_ratio": expected}
    day = pre[-1]
    observed = raw[day] / adj[day]
    return {
        "consistent": abs(observed - expected) / expected <= tol,
        "observed_pre_split_ratio": round(observed, 6),
        "expected_ratio": expected,
        "compared_session": day.isoformat(),
    }


def latest_french_breakpoint(zip_bytes: bytes) -> dict:
    """Last monthly row of Ken French ME_Breakpoints: month, count column, 20th percentile."""
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        text = zf.read(zf.namelist()[0]).decode("latin-1")
    rows = [r for r in csv.reader(io.StringIO(text)) if r and r[0].strip().isdigit() and len(r[0].strip()) == 6]
    last = rows[-1]
    values = [v.strip() for v in last]
    p20 = float(values[5])  # columns: month, count, 5%, 10%, 15%, 20%, ...
    return {"month": values[0], "count_column": int(values[1]), "p20_millions": p20, "p20_usd": p20 * 1e6}


def overall_status(results: list[CheckResult]) -> str:
    statuses = {r.status for r in results}
    if "FAIL" in statuses:
        return "FAILED"
    if "BLOCKED" in statuses:
        return "INCOMPLETE"
    return "PASSED"


def render_report(results: list[CheckResult], *, run_at: str) -> str:
    lines = [
        f"# Data-source smoke test — {run_at[:10]}",
        "",
        f"Run at (UTC): {run_at}. Overall: **{overall_status(results)}**.",
        "",
        "This checks endpoint availability, entitlement, pagination, completeness and rate-limit behaviour only. "
        "It is an operational check, **not investment performance** and not data-quality certification. "
        "Raw responses are archived under `archive/smoke/` (gitignored; keys redacted).",
        "",
        "| Check | Status | Code | HTTP | Retrieved at (UTC) | Detail |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        detail = "; ".join(f"{k}={v}" for k, v in r.detail.items())
        lines.append(f"| {r.name} | {r.status} | {r.code or ''} | {r.http_status or ''} | {r.retrieved_at or ''} | {detail} |")
    lines.append("")
    return "\n".join(lines)
