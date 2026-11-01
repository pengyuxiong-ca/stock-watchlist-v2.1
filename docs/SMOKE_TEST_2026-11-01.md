# Data-source smoke test — 2026-11-01

Run at (UTC): 2026-11-01T13:39:18.813366+00:00. Overall: **INCOMPLETE**.

This checks endpoint availability, entitlement, pagination, completeness and rate-limit behaviour only. It is an operational check, **not investment performance** and not data-quality certification. Raw responses are archived under `archive/smoke/` (gitignored; keys redacted).

| Check | Status | Code | HTTP | Retrieved at (UTC) | Detail |
|---|---|---|---|---|---|
| french_me_breakpoints | PASS |  | 200 | 2026-11-01T13:39:18.813367+00:00 | month=202609; count_column=1070; p20_millions=1085.76; p20_usd=1085760000.0 |
| massive_all_checks | BLOCKED | AUTH_ERROR |  |  | reason=MASSIVE_API_KEY not set |
| sec_all_checks | BLOCKED | AUTH_ERROR |  |  | reason=SEC_USER_AGENT not set |
| alpha_vantage_earnings_calendar | BLOCKED | AUTH_ERROR |  |  | reason=ALPHAVANTAGE_API_KEY not set |
