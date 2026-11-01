# Claude Code Instructions — Stock Watchlist System v2.1

**Read in this order:** `docs/SESSION_HANDOFF.md`, `docs/ISSUE_RESOLUTIONS.md`, `docs/SPEC.md`, `docs/PLAN.md`, `docs/SOURCES.md`, `config/research.yml`.

This folder is a **project handoff**, not live access to the private ChatGPT session or a complete transcript. v2.1 explicitly supersedes the flawed weights and implementation order in an earlier handoff. Do not reproduce 30/30/20/20 or the old undefined statuses.

## Non-negotiable gates

1. Work in Plan Mode first. Complete **Task 0: data vendor/PIT feasibility**. Do not write a strategy backtest until PIT security master/delistings, adjusted prices, as-filed fundamentals and cost assumptions are available and documented.
2. No historical analyst consensus feed is assumed. Revisions model is disabled until a trustworthy licensed PIT feed is available and training-only overlap/coverage tests pass in **Task 3**.
3. Implement deterministic tests before implementation; source and timestamp all decisions. Historical facts use `available_at <= asof`, plus conservative next-session execution.
4. The base universe and NYSE size breakpoint denominator are explicitly defined in `docs/SPEC.md`; preserve delisted companies in historical samples.
5. Enforce component data coverage exactly. Show unranked companies with reason codes; no silent zero-fill or weight redistribution.
6. Only one primary equity promotion metric: net OOS annualized information ratio vs SPY total return. No holdout weight optimization. All proposed thresholds remain hypotheses, not validated strategies.
7. Keep candidate `state`, `risk_flags`, and report `summary_state` in different schema fields. `TRADE_REVIEW` still needs explicit human approval.
8. CSP accounts are **manual inputs**. Full collateral and 15% proposed name cap apply to standard one-contract positions; adjusted deliverables are handled contract-by-contract. No broker access and no automated orders.
9. Cite exactly titled/source pages. The Cboe PUT index is on **SPX** and cannot validate individual equity options results.
10. Do not claim source data, unit-test results, backtests or actual market prices unless they exist and have been executed/verified.

## First prompt

Enter Plan Mode. Read the entire v2.1 spec and issue resolution log. Produce `docs/DATA_FEASIBILITY.md` evaluating historical U.S. stock membership, delisting returns, adjusted/raw pricing, as-filed financial fact timestamps, and optional historical consensus sources. Show a free-data MVP path versus a licensed-PIT validation path and identify which acceptance criteria cannot be met. Do not implement scoring or trading yet.
