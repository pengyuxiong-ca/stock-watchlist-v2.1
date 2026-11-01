# Primary Source Register — exact links and scope

**Verified against publicly accessible source pages on 2026-11-01.** These support *methodology and risk descriptions*, **not** the efficacy of our specific weights or portfolio construction. A research implementation must attach SEC accession URLs to individual-company claims rather than citing these generic documentation links.

| ID | Exact title, institution / author | Exact source URL | What it supports — and does **not** support |
|---|---|---|---|
| SEC-API-2025 | **EDGAR Application Programming Interfaces (APIs)**, U.S. Securities and Exchange Commission, updated 2025-04-08 | https://www.sec.gov/search-filings/edgar-application-programming-interfaces | Submissions, filings, original context timestamps/XBRL endpoints; **not** historical analyst forecasts or a ready-made point-in-time security master. |
| SEC-INDEX | **Accessing EDGAR Data**, U.S. SEC | https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data | SEC filing index information for reconstructing disclosures; **not** stock total-return prices. |
| NBER-MOM-2015 | **Fundamentally, Momentum is Fundamental Momentum**, Robert Novy-Marx, NBER Working Paper **20984**, Feb 2015 | https://www.nber.org/papers/w20984 | Historical evidence that earnings momentum and price momentum can be related; **not** validation of our model weights or a universal rho cutoff. |
| NBER-PROF-2025 | **Profitability Retrospective: What Have We Learned?**, Robert Novy-Marx and Mamdouh Medhat, NBER Working Paper **33601**, Mar 2025 | https://www.nber.org/papers/w33601 | Evidence for examining operating profitability/quality factors; **not** proof that 40% weighting is optimal. |
| SSRN-REPL-2017 | **Replicating Anomalies**, Kewei Hou, Chen Xue and Lu Zhang, working paper | https://papers.ssrn.com/sol3/Papers.cfm?abstract_id=2961979 | Empirical concern about false discoveries / microcap effects; **not** a mandate for a particular liquidity cutoff. |
| LSEG-IBES | **I/B/E/S via WRDS**, Wharton Research Data Services, LSEG datasets | https://wrds-www.wharton.upenn.edu/pages/about/data-vendors/lseg/ | Existence of separately maintained historical analyst-estimate datasets; **does not establish the user's subscription or license.** |
| LSEG-EST | **Broker Estimates — I/B/E/S**, LSEG | https://www.lseg.com/en/data-catalogue/company-data/ibes-estimates/broker-estimates | Analyst estimates data and historical coverage descriptions; **does not imply free programmatic access.** |
| OIC-CSP | **Cash-Secured Put**, Options Industry Council | https://www.optionseducation.org/strategies/all-strategies/cash-secured-put | Put assignment obligation, cash collateral and limited premium upside / substantial downside. |
| FINRA-ASSIGN | **Trading Options: Understanding Assignment**, FINRA | https://syndication.finra.org/content/trading-options-understanding-assignment | Standard equity option assignment mechanics. **Adjusted contracts can have nonstandard deliverables.** |
| CBOE-PUT | **Index Insights: September 2026 — PutWrite Indices**, Cboe Global Markets | https://www.cboe.com/insights/posts/index-insights-september-2026/ | Cboe PUT sells **SPX index puts** against Treasury-bill collateral. **Not evidence of profitability of individual-stock CSP selling.** |

## Source-quality operating rules

1. Never write “OpenAI / SEC primary filings”; the correct publishing institution is **U.S. Securities and Exchange Commission** for SEC material.
2. Do not cite `https://www.nber.org/` as if it supports a particular paper; use the exact working paper page above.
3. A website about a strategy is not proof that strategy outperforms.
4. When a page is not time-stamped, preserve retrieval date and do not invent a publication date.
5. For stock-specific statements use exact filing accession, release or agency document, and *publication time*; for options use quote and contract-specific provenance.
6. Data vendors are *potential* sources; record rights, pricing and actual subscription in the Phase 0 data-feasibility report.
