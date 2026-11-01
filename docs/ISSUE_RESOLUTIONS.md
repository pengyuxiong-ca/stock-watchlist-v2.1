# Resolution of Eight User-Identified Gaps — v2.1

| # | Gap acknowledged | Decision | Enforcement / test | Where |
|---|---|---|---|---|
| 1 | Overlap was acknowledged but tested after combined scoring | Revisions disabled in baseline; overlap diagnostics in Task 3, training-only; correlation >=0.70 blocks enhanced combo absent design amendment | Synthetic highly-correlated features fail enhanced gate | SPEC §4; PLAN Task 3 |
| 2 | No PIT historical consensus from free filings | Phase 0 explicit vendor feasibility gate; core 40/30/30 baseline needs no analyst estimates; enhanced disabled without PIT feed | Missing vendor -> `DISABLED_NO_PIT_VENDOR`, no enhanced backtest | SPEC §2; PLAN Task 0 |
| 3 | “Missing data blocks rank” had no minimum | Quality >=2/3, valuation >=1/2, 12–1 momentum mandatory with >=240/252 observed days and endpoints; 20 valid volume days; peer >=20 | Partial-missing metric fixtures pass/fail exactly | SPEC §§3–4; PLAN Task 3 |
| 4 | Many performance metrics with no chosen winner | Single primary equity metric net annualized OOS IR vs SPY TR; fixed top-50 equal-weight monthly; predeclared >0.25 promotion cutoff; secondary descriptive | Holdout evaluator only checks this metric; all costs frozen pretest | SPEC §8; PLAN Tasks 0 & 8 |
| 5 | Per-security states mixed with report-wide state | Six per-security enum values; separate `risk_flags`; report level `HAS_TRADE_REVIEW_CANDIDATES`/`NO_TRADE_REVIEW_CANDIDATES`; no `SETUP_READY` or `REVIEW_REQUIRED` status | Enum serialization tests and no-order property | SPEC §7; PLAN Task 4 |
| 6 | 15% cap may preclude 100-share put in small account | Keep provisional cap visible; require user-entered NLV/cash; rejected position sizes are valid results; changes need explicit version approval | $50 strike standard contract requires $5,000, minimum NLV >$33,333 under 15% | SPEC §6; PLAN Task 6 |
| 7 | Sources mislabeled and generic | Exact URL/title/author/date, claim mapping and SEC issuer-label correction; SPX PUT index restricted to SPX illustration | Source IDs and URLs required; no NBER homepage used as primary reference | SOURCES; PLAN Task 7 |
| 8 | Market-cap ranking denominator undefined | NYSE common stocks meeting as-of structural base universe; apply monthly NYSE P20 breakpoint to base universe NYSE/Nasdaq/NYSE American; include delisted membership | Test NYSE-only percentile, historical symbol status and coverage counts | SPEC §3; PLAN Task 2 |

## Additional defects fixed

- Date-only filing facts require an availability lag; avoid same-close execution.
- Negative earnings/FCF yields count as observed poor figures, not missing data.
- Historical option backtesting separately requires historical option chains. Current quote suitability is not validation of a put-selling return strategy.
- No source should be used to imply that the Cboe PUT index equals individual-stock put writing.
- The original v2.0 design and full Deep Research report are not embedded; v2.1 supersedes the **handoff summary**, and full report reconciliation is still an open task.
