# Roadmap

Version 1.0 compares five CRE99 books, 40 margin stresses and four tenor diagnostics with a pinned external implementation. The [comparison](validation.md#independent-implementation) retains the three six-month exceptions and their attribution. External coverage is limited to the matched product and collateral conventions.

Version 0.4 covers several margin agreements within a legal netting set and one agreement across complete legal sets. The [seven matched cases](../README.md#legal-sets-and-margin-agreements) reconcile RC, add-ons, multipliers and collateral. [Agreement checks](validation.md#margin-agreement-checks) · [Collateral checks](validation.md#collateral-inventory-checks)

| Version | Work | Evidence to retain |
|---|---|---|
| 1.1 | **Broader instrument lifecycle.** Add variable-notional rate and credit schedules, then additional option exercise styles and asset-or-nothing payoffs where the supervisory treatment is specified and independently testable. | Validate contractual dates, time-weighted average notional and payoff equivalence before aggregating exposure. |
| 1.2 | **Larger data study.** Use more reporting weeks and separate fit and holdout windows. Compare the observed and generated marginals and concentrate on thin families such as single-name CDS. Add a separate adapter to ingest valuations from a public pricing implementation. | Publish coverage by currency, product and tenor. Retain explicit missingness and censoring. Compare EAD on matched books with fixed netting and collateral terms. |

CCP capital, local regulatory overlays, RWA, CVA and pricing can consume the exposure outputs when an identified use case warrants a separate implementation.
