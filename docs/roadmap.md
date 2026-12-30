# Roadmap

**Current version: v1.4.1** · **Next review: v1.5 simulation**

| Version | Focus | Status |
|---|---|---|
| v0.1–v0.4 | Core engine, portfolio analytics, collateral and margin agreements | Complete |
| v1.0 | Independent implementation comparison | Complete with three documented discrepancies |
| v1.1 | Advanced instrument coverage | Complete |
| v1.2 | Empirical calibration and QuantLib integration | Complete |
| v1.3 | Empirical model validation and remediation | Complete with open validation findings |
| v1.3.1 | Package layout, dashboard modules, versioned file contracts and reproducible checks | Complete |
| v1.4 | Multi-asset valuation and EAD attribution | Complete on matched synthetic book |
| v1.4.1 | [Historical market replay](history.md) across five matched windows | Complete |
| v1.5 | Monte Carlo exposure benchmarking | Proposed |
| v2.0 | Final validation and publication | Proposed |

## v1.3 · Empirical model validation and remediation

**Question.** Why did the FX forward median fall from USD 9.13m in the fit window to USD 2.68m in the holdout while the generator produced USD 8.31m?

The [validation report](flow-validation.md) traces the shift to changes in reported platform mix and within-group amounts. The selected alternative lost its advantage on the two fresh days. Keep the conditional baseline and collect more non-overlapping retests before changing the generator.

**Review point.** See the [two-date attribution results](valuation.md) for the matched experiment.

## v1.4 · Multi-asset valuation and EAD attribution

**Question.** What explains the change in portfolio EAD between two valuation dates?

| Asset class | Matched valuation coverage |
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
