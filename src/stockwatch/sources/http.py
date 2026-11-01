"""Rate-limited, archiving vendor HTTP client (DECISIONS DI-5, DI-8, DI-9).

The transport is injected so that the client is fully testable offline. Every response
is classified with the DI-8 taxonomy and archived (gzip JSON, redacted URL and body,
``retrieved_at``) when an archive directory is configured.
"""

from __future__ import annotations

import gzip
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from stockwatch.credentials import Secret, redact
from stockwatch.sources.errors import VendorError, backoff_seconds, classify

Transport = Callable[[str, Mapping[str, str]], tuple[int, str]]


@dataclass(frozen=True)
class Response:
    label: str
    url_redacted: str
    status: int | None
    body: str
    retrieved_at: datetime
    error: VendorError | None
    attempts: int = 1
    backoffs: tuple[float, ...] = field(default_factory=tuple)
    exc: str | None = None

    def json(self):
        return json.loads(self.body)


def urllib_transport(timeout: float = 60.0) -> Transport:
    def transport(url: str, headers: Mapping[str, str]) -> tuple[int, str]:
        request = urllib.request.Request(url, headers=dict(headers))
        try:
            with urllib.request.urlopen(request, timeout=timeout) as resp:
                return resp.status, resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as err:
            return err.code, err.read().decode("utf-8", errors="replace")

    return transport


class VendorClient:
    def __init__(
        self,
        *,
        transport: Transport,
        archive_dir: Path | None,
        secrets: tuple[Secret, ...],
        history_days: int,
        auth_header: tuple[str, str] | None = None,
        extra_headers: Mapping[str, str] | None = None,
        min_interval_s: float = 0.0,
        max_retries: int = 3,
        monotonic: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        now_utc: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._transport = transport
        self._archive_dir = archive_dir
        self._secrets = secrets
        self._history_days = history_days
        self._headers = dict(extra_headers or {})
        if auth_header:
            self._headers[auth_header[0]] = auth_header[1]
        self._min_interval = min_interval_s
        self._max_retries = max_retries
        self._monotonic = monotonic
        self._sleep = sleep
        self._now_utc = now_utc
        self._last_call: float | None = None

    def _respect_interval(self) -> None:
        if self._last_call is not None and self._min_interval > 0:
            wait = self._min_interval - (self._monotonic() - self._last_call)
            if wait > 0:
                self._sleep(wait)
        self._last_call = self._monotonic()

    def get(
        self,
        url: str,
        *,
        label: str,
        requested_date: date | None = None,
        result_count: Callable[[str], int | None] | None = None,
    ) -> Response:
        backoffs: list[float] = []
        attempt = 0
        while True:
            attempt += 1
            self._respect_interval()
            retrieved_at = self._now_utc()
            status, body, exc = None, "", None
            count = None
            try:
                status, body = self._transport(url, self._headers)
                if result_count and status == 200:
                    count = result_count(body)
            except Exception as err:  # transport and parsing failures are classified, never raised
                exc = err
            error = classify(status, body, requested_date=requested_date, now_utc=retrieved_at,
                             history_days=self._history_days, result_count=count, exc=exc)
            if error is VendorError.RATE_LIMITED and attempt <= self._max_retries:
                delay = backoff_seconds(attempt - 1)
                backoffs.append(delay)
                self._sleep(delay)
                continue
            response = Response(
                label=label,
                url_redacted=redact(url, *self._secrets),
                status=status,
                body=redact(body, *self._secrets),
                retrieved_at=retrieved_at,
                error=error,
                attempts=attempt,
                backoffs=tuple(backoffs),
                exc=redact(f"{type(exc).__name__}: {exc}", *self._secrets) if exc else None,
            )
            self._archive(response)
            return response

    def _archive(self, response: Response) -> None:
        if self._archive_dir is None:
            return
        self._archive_dir.mkdir(parents=True, exist_ok=True)
        record = {
            "label": response.label,
            "url": response.url_redacted,
            "status": response.status,
            "retrieved_at": response.retrieved_at.isoformat(),
            "error": response.error.value if response.error else None,
            "attempts": response.attempts,
            "backoffs": list(response.backoffs),
            "exc": response.exc,
            "body": response.body,
        }
        path = self._archive_dir / f"{response.label}.json.gz"
        n = 1
        while path.exists():  # archives are append-only evidence (DI-5): never overwrite
            n += 1
            path = self._archive_dir / f"{response.label}-{n}.json.gz"
        path.write_bytes(gzip.compress(json.dumps(record, sort_keys=True).encode("utf-8"), mtime=0))
