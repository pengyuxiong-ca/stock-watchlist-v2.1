# Stock Watchlist v2.1 — ChatGPT → Claude Code handoff

This is a **new superseding handoff**, addressing eight issues identified after the prior v2.0 package. It does not grant Claude Code live access to this ChatGPT session or include the original Deep Research report.

## Start

1. Download and unzip `stock-watchlist-v2.1-claude-handoff.zip` into a local project folder.
2. From a terminal, `cd stock-watchlist-v2.1` and run `claude`.
3. Claude Code will read project instructions in `CLAUDE.md`. In its prompt, ask: **“Read the v2.1 spec and enter Plan Mode. Execute Task 0: data feasibility and source verification only. Do not implement scoring or trading.”**

## Files

- `CLAUDE.md` — persistent project instructions and critical no-lookahead/risk rules.
- `docs/SPEC.md` — complete v2.1 design and deterministic rules.
- `docs/PLAN.md` — 10 ordered, test-first implementation tasks, including pre-implementation data gates.
- `docs/ISSUE_RESOLUTIONS.md` — mapping of all eight critiques to explicit changes and tests.
- `docs/SOURCES.md` — source register with precise papers, SEC documentation and correct SPX caveat.
- `docs/SESSION_HANDOFF.md` — compact status/decision summary.
- `config/research.yml` — proposed fixed configuration, clearly marked unvalidated and with cost inputs intentionally unset.

## Honest limitations

No actual trading signals, performance validation, broker data or live account integrations have been produced. Historical PIT prices/fundamentals, delistings, and quote-executable options data may require licensed sources. Do not substitute hypothetical fixtures for empirical proof.

## GitHub collaboration

Use a **private** GitHub repository to share project files between ChatGPT and Claude Code; commit specifications, decision logs and audited results. Private ChatGPT messages do not automatically sync to Claude Code. Never commit brokerage credentials or account identifiers. Keep sensitive account snapshots local and out of source control.
