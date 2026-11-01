"""Vendor error taxonomy (DECISIONS DI-8).

Separates genuinely missing market data (``NO_DATA``) from availability timing,
authorization, plan entitlement, history window, rate limiting and provider failures.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from stockwatch.credentials import Secret, redact

ET = ZoneInfo("America/New_York")
_HISTORY_HINTS = ("timeframe", "history", "older than", "historical")
_AUTH_HINTS = ("api key", "apikey", "unknown api key", "invalid key")
_ENTITLEMENT_HINTS = ("premium", "upgrade", "not entitled", "not included in your plan")
_RATE_HINTS = ("rate limit", "requests per day", "requests per minute", "call frequency")


class VendorError(StrEnum):
    NOT_YET_AVAILABLE = "NOT_YET_AVAILABLE"
    AUTH_ERROR = "AUTH_ERROR"
    ENTITLEMENT_ERROR = "ENTITLEMENT_ERROR"
    HISTORY_WINDOW_EXCEEDED = "HISTORY_WINDOW_EXCEEDED"
    RATE_LIMITED = "RATE_LIMITED"
    NO_DATA = "NO_DATA"
    PROVIDER_ERROR = "PROVIDER_ERROR"


def _has(text: str, hints: tuple[str, ...]) -> bool:
    lowered = text.lower()
    return any(h in lowered for h in hints)


def _classify_403(body: str, requested_date: date | None, now_et: datetime, history_days: int) -> VendorError:
    if requested_date is not None:
        available_from = datetime.combine(requested_date + timedelta(days=1), datetime.min.time(), tzinfo=ET)
        if now_et < available_from:
            return VendorError.NOT_YET_AVAILABLE
        if _outside_window(requested_date, now_et, history_days):
            return VendorError.HISTORY_WINDOW_EXCEEDED
    if _has(body, _HISTORY_HINTS):
        return VendorError.HISTORY_WINDOW_EXCEEDED
    if _has(body, _AUTH_HINTS):
        return VendorError.AUTH_ERROR
    return VendorError.ENTITLEMENT_ERROR


def _outside_window(requested_date: date | None, now_et: datetime, history_days: int) -> bool:
    return requested_date is not None and (now_et.date() - requested_date).days > history_days


def _is_empty(payload: dict) -> bool:
    if "results" in payload:
        return not payload["results"]
    return any(payload.get(k) == 0 for k in ("resultsCount", "queryCount", "count"))


def _classify_200(body: str, result_count: int | None, out_of_window: bool) -> VendorError | None:
    if result_count is not None:
        empty = result_count == 0
    else:
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, TypeError):
            return VendorError.PROVIDER_ERROR
        if isinstance(payload, dict):
            notice_keys = [k for k in ("Information", "Note", "Error Message") if k in payload]
            if notice_keys or payload.get("status") == "ERROR":
                notice = " ".join(str(payload.get(k, "")) for k in (*notice_keys, "error", "message"))
                if _has(notice, _RATE_HINTS):
                    return VendorError.RATE_LIMITED
                if _has(notice, _AUTH_HINTS):
                    return VendorError.AUTH_ERROR
                if _has(notice, _ENTITLEMENT_HINTS):
                    return VendorError.ENTITLEMENT_ERROR
                return VendorError.PROVIDER_ERROR
        empty = isinstance(payload, dict) and _is_empty(payload)
    if not empty:
        return None
    return VendorError.HISTORY_WINDOW_EXCEEDED if out_of_window else VendorError.NO_DATA


def classify(
    status: int | None,
    body: str,
    *,
    requested_date: date | None,
    now_utc: datetime,
    history_days: int,
    result_count: int | None = None,
    exc: BaseException | None = None,
) -> VendorError | None:
    """Return the DI-8 code for a vendor response, or ``None`` for a usable 200 with data."""
    if exc is not None or status is None:
        return VendorError.PROVIDER_ERROR
    if status == 401:
        return VendorError.AUTH_ERROR
    if status == 403:
        return _classify_403(body, requested_date, now_utc.astimezone(ET), history_days)
    if status == 429:
        return VendorError.RATE_LIMITED
    if status == 200:
        return _classify_200(body, result_count, _outside_window(requested_date, now_utc.astimezone(ET), history_days))
    return VendorError.PROVIDER_ERROR


def backoff_seconds(attempt: int, base: float = 12.5, cap: float = 300.0) -> float:
    """Deterministic exponential backoff for RATE_LIMITED retries (recorded by callers)."""
    return min(cap, base * 2**attempt)


def format_error(code: VendorError, url: str, *secrets: Secret) -> str:
    return f"{code.value}: {redact(url, *secrets)}"
