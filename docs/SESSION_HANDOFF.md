# Session Handoff — v2.1

Date: 2026-11-01. This is a **structured export of decisions**, not direct or continuous access to a private ChatGPT session and **not** a verbatim Deep Research report.

## Objective

Develop an evidence-grounded U.S. stock research watchlist with distinct established-quality, speculative-catalyst and cash-secured-put suitability pathways. Implement with point-in-time data integrity, historical delistings, explicit risk constraints and no automatic trade execution.

## What changed since v2.0

A design review found eight contradictions: double-counting of earnings/revisions vs price momentum, lack of PIT consensus data, unspecified missingness threshold, no primary success metric, conflated states, a one-contract CSP account-size floor, untraceable/mislabeled sources, and an undefined universe denominator.

All eight are addressed in `docs/ISSUE_RESOLUTIONS.md` and the authoritative `docs/SPEC.md`. **Do not implement the obsolete 30/30/20/20 model or nine-task order from the earlier handoff.** Treat the v2.1 spec and plan as the current design.

## Key decisions

- First task is Phase 0 **data feasibility**: determine historical security membership/delistings, total-return prices, as-filed financials and realistic cost data. If missing, offline fixtures are okay but no original historical validation is permitted.
- No PIT analyst-consensus license assumed. Default equity score 40% quality, 30% 12–1 price momentum, 30% valuation (hypothesis only). Enhanced 35/30/20/15 with revisions disabled until legitimate data and training-only overlap diagnostics.
- Universe: historical NYSE/Nasdaq/NYSE American primary-listed common shares; size breakpoint is **NYSE-listed common stock capitalization 20th percentile at each t**. Include historically delisted securities; exclude ADRs and funds from core model. Event universe broader.
- Quality requires >=2/3 financials, valuation >=1/2, momentum valid 12–1 with 252-session history and >=240 valid observations; companies failing evidence gate remain visible as unranked.
- Test overlap during Task 3 **before** enhanced scoring. Thresholds are engineering policies (rho >=0.70 blocks; revision coverage <80% blocks), not validated alpha criteria.
- One primary equity success metric: **net-of-cost OOS annualized information ratio vs SPY total return**, top 50 equal-weight monthly next-session rebalance, provisional IR >0.25 hurdle for paper-monitoring review, >=36 untouched months. Drawdown/Sharpe diagnostics never replace the selection criterion.
- Candidate status enum is independent of `risk_flags` and global report status. `TRADE_REVIEW` means objective gates passed but human approval still pending.
- Manual account NLV and cash inputs initially; 15% proposed name cap can make one standard option contract infeasible. No cap relaxation without explicit approval. No account connectors or execution.
- Correct primary-source attribution and exact scholarly paper URLs, no use of the SPX PutWrite index as if it tests TSLA/NVDA puts.

## Claude Code next action

Read `CLAUDE.md`, `docs/SPEC.md`, `docs/PLAN.md`, `docs/SOURCES.md`, and `config/research.yml`; in Plan Mode, deliver the Phase 0 data-feasibility report with one candidate free-data path and one licensed-data path, including cost, limitations and pass/fail gates. Do not code the full rankings or run a backtest until the data constraints are explicit.

## Missing artifacts

The complete original Deep Research report and original v2.0 specification are **not** in this handoff; add them as reference-only materials if available. Treat this as a v2.1 superseding specification, not an exact reproduction of those earlier artifacts.
