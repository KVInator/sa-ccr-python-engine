# Roadmap

**Current version: v1.2.0** · **Next milestone: v1.3, planned and unstarted**

| Version | Focus | Status |
|---|---|---|
| v0.1–v0.4 | Core engine, portfolio analytics, collateral and margin agreements | Complete |
| v1.0 | Independent implementation comparison | Complete with three documented discrepancies |
| v1.1 | Advanced instrument coverage | Complete |
| v1.2 | Empirical calibration and QuantLib integration | Complete |
| v1.3 | Empirical model validation and remediation | Next |
| v1.4 | Multi-asset valuation and EAD attribution | Proposed |
| v1.5 | Monte Carlo exposure benchmarking | Proposed |
| v2.0 | Final validation and publication | Proposed |

## v1.3 · Empirical model validation and remediation

**Question.** Why did the FX forward median fall from USD 9.13m in the fit window to USD 2.68m in the holdout while the generator produced USD 8.31m?

An exploratory calculation reweighted the fit observations using holdout currency-pair shares on overlapping pairs. The resulting median was about USD 9.06m. Reproduce this calculation first, then investigate changes within pairs and possible reporting effects. The cause remains open.

1. Expand to 6–12 months of public data where available. Track daily coverage, changes in reporting, censoring, missing fields and thin samples. Keep SEC and CFTC single-name CDS separate.
2. Run rolling calibration and out-of-time tests. Measure drift using the Population Stability Index, Kolmogorov–Smirnov statistics, Wasserstein distances and bootstrap confidence intervals.
3. Compare alternative distribution fits and portfolio generators against the frozen v1.2 baseline. Reserve fresh observations for evaluating remediation.
4. Quantify the effect of calibration errors on EAD using matched portfolios with controlled netting, collateral and valuation assumptions.

Publish distribution overlays, empirical CDFs, Q–Q plots, stability heatmaps and rolling performance charts in both the dashboard and executed notebook. Write a validation report covering evidence, severity, limitations, remediation, retest results and residual risk.

**Review point.** Reassess the scope and priority of v1.4 and v1.5 after the validation results are available.

## v1.4 · Multi-asset valuation and EAD attribution

**Question.** What explains the change in portfolio EAD between two valuation dates?

| Asset class | Proposed valuation coverage |
|---|---|
| Rates | IRS, FRA, OIS, caps, floors and swaptions |
| FX | Forwards and vanilla options |
| Credit | Single-name CDS and index CDS proxies |
| Equity and commodities | Forwards and European options |

Use discount, projection and credit hazard curves plus volatility inputs where reliable data permit. Document proxies and synthetic assumptions. Compare parallel and non-parallel curve shocks, FX, volatility and credit spread shocks. Replay margin calls alongside the frozen-collateral baseline.

Reconcile opening and closing EAD in a waterfall covering new and matured trades, passage of time, market moves, collateral, netting, supervisory components and interactions. Show the attribution order and allow drill-down by counterparty, netting set and trade.

## v1.5 · Monte Carlo counterparty exposure benchmarking

**Question.** When and why do regulatory and simulated economic exposures diverge?

Build a separate simulation for selected matched portfolios. Candidate models include one-factor Hull–White for rates, geometric Brownian motion for FX and equity, and a positive spread process for credit with correlated risk factors.

Publish exposure profiles, expected exposure, EPE, effective EPE and 95th and 99th percentile future exposure. Compare collateralised and uncollateralised cases and quantify netting benefits. Report convergence and sampling uncertainty. Explain differences in horizon, definitions and assumptions before interpreting gaps against SA-CCR.

## v2.0 · Final validation and publication

- Independently benchmark new calculations, including margined options. Resolve or document the three outstanding six-month swap discrepancies with reproducible evidence.
- Run convergence studies, scalability benchmarks and large synthetic portfolio tests.
- Consolidate the validation report, methodology, assumptions and limitations. Refresh the dashboard, executed notebook, figures and README together.
- Audit the repository and reproduce the published results from a clean installation.

## Scope

Keep the project focused on bilateral counterparty exposure. Full XVA, FRTB, RWA and capital engines, CCP requirements, local regulatory overlays and a general exotic pricing library remain outside this roadmap.

## Completed milestones

Version 1.2 tests seven samples out of time, reconciles 15 instrument fixtures numerically and reprices a matched EUR swap book. [Data, findings and reproduction](market-study.md)

Version 1.1 adds contractual principal schedules, Bermudan swaptions, single-payment exercise styles and single-name asset digitals. The [instrument study](../README.md#how-contract-terms-change-exposure) holds marks fixed to isolate the exposure mechanics. [Analytical checks](validation.md#instrument-lifecycle-checks)

Version 1.0 compares five CRE99 books, 40 margin stresses and four tenor diagnostics with a pinned external implementation. The [comparison](validation.md#independent-implementation) retains the three six-month exceptions and their attribution. External coverage is limited to the matched product and collateral conventions.

Version 0.4 covers several margin agreements within a legal netting set and one agreement across complete legal sets. The [seven matched cases](../README.md#legal-sets-and-margin-agreements) reconcile RC, add-ons, multipliers and collateral. [Agreement checks](validation.md#margin-agreement-checks) · [Collateral checks](validation.md#collateral-inventory-checks)
