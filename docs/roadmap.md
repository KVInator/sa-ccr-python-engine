# Roadmap

Version 0.3 adds itemised cash and eligible sovereign bonds, with signed recognition,
security and FX haircuts, and separate collateral valuations for margined and
unmargined calculation views. The dashboard, notebook and Excel audit expose
the same reconciliation. [Collateral evidence](validation.md#collateral-inventory-checks)

| Version | Work | Evidence to retain |
|---|---|---|
| 0.4 | **Margin agreement hierarchy.** Model legal netting sets, margin agreements, and memberships explicitly. Implement several agreements within one legal set and one shared agreement across sets under CRE52.74–.76. | Reconcile RC and PFE across sub-sets, prove collateral conservation, and exercise both positive and negative shared collateral with mixed-sign MTM. Document the chosen allocation policy. |
| 1.0 | **Independent implementation comparison.** Compare this engine with a second implementation on identically mapped public and synthetic portfolios. Attribute differences to trade conventions, collateral or numerical precision. | Retain inputs, stage-level differences and permitted tolerances. Include a stress sweep on MPOR, hedge direction and collateral, with the original reference examples retained. |
| 1.1 | **Broader instrument lifecycle.** Add variable-notional rate and credit schedules, then additional option exercise styles and asset-or-nothing payoffs where the supervisory treatment is specified and independently testable. | Validate contractual dates, time-weighted average notional and payoff equivalence before aggregating exposure. |
| 1.2 | **Larger data study.** Use more reporting weeks and separate fit and holdout windows. Compare the observed and generated marginals and concentrate on thin families such as single-name CDS. Add a separate adapter to ingest valuations from a public pricing implementation. | Publish coverage by currency, product and tenor. Retain explicit missingness and censoring. Compare EAD on matched books with fixed netting and collateral terms. |

CCP capital, local regulatory overlays, RWA, CVA and pricing can consume the exposure outputs when an identified use case warrants a separate implementation.
