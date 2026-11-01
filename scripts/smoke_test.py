"""Authenticated data-source smoke test (plan task T0.3). Run manually:

    uv run python scripts/smoke_test.py

Credentials come from env vars or the gitignored .env (MASSIVE_API_KEY, ALPHAVANTAGE_API_KEY,
SEC_USER_AGENT). Missing credentials mark the related checks BLOCKED (AUTH_ERROR) without any
network call. Raw responses are archived (keys redacted, never overwritten) under
archive/smoke/<UTC run timestamp>/; the summary is written to docs/SMOKE_TEST_<ET date>.md.
This is an operational check, not investment performance. Check logic: stockwatch.smoke_checks.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from stockwatch.credentials import MissingCredentialError, load_api_key
from stockwatch.smoke_checks import run_all

ROOT = Path(__file__).resolve().parents[1]
ET = ZoneInfo("America/New_York")


def main() -> int:
    started = datetime.now(timezone.utc)
    keys = {}
    for name in ("MASSIVE_API_KEY", "SEC_USER_AGENT", "ALPHAVANTAGE_API_KEY"):
        try:
            keys[name] = load_api_key(name, dotenv_path=ROOT / ".env")
        except MissingCredentialError:
            pass
    archive = ROOT / "archive" / "smoke" / started.strftime("%Y%m%dT%H%M%SZ")
    report, _ = run_all(archive, keys=keys)
    out = ROOT / "docs" / f"SMOKE_TEST_{started.astimezone(ET).date().isoformat()}.md"
    out.write_text(report)
    print(report)
    print(f"wrote {out.relative_to(ROOT)}; archive {archive.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
