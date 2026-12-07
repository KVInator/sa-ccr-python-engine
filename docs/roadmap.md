# Roadmap

Version 0.2 adds a shared exposure explorer, the executed notebook, and reproducible
margin sensitivities on the published book. The current calculation covers bilateral
cash collateral with one margin arrangement per netting set. Each methodology
extension needs its own test portfolio and independent reference before joining the
default demo.

| Version | Work | Evidence to retain |
|---|---|---|
| 0.3 | **Collateral inventory.** Add an eligible collateral schema with asset class, issuer/grade, currency, segregation, direction, and price. Compute supervisory security and FX haircuts and holding-period scaling. Keep gross positions and adjusted amounts in the audit. | Reconcile cash and non-cash positions against hand cases for received and posted collateral. Test same currency, FX mismatch, segregated cash, and long holding periods. |
| 0.4 | **Margin agreement hierarchy.** Model legal netting sets, margin agreements, and memberships explicitly. Implement several agreements within one legal set and one shared agreement across sets under CRE52.74–.76. | Reconcile RC and PFE across sub-sets, prove collateral conservation, and exercise both positive and negative shared collateral with mixed-sign MTM. Document the chosen allocation policy. |
| 1.0 | **Independent implementation comparison.** Compare this engine with a second implementation on identically mapped public and synthetic portfolios. Attribute differences to trade conventions, collateral or numerical precision. | Retain inputs, stage-level differences and permitted tolerances. Include a stress sweep on MPOR, hedge direction and collateral, with the original reference examples retained. |
| 1.1 | **Broader instrument lifecycle.** Add variable-notional rate and credit schedules, then additional option exercise styles and asset-or-nothing payoffs where the supervisory treatment is specified and independently testable. | Validate contractual dates, time-weighted average notional and payoff equivalence before aggregating exposure. |
| 1.2 | **Larger data study.** Use more reporting weeks and separate fit and holdout windows. Compare the observed and generated marginals and concentrate on thin families such as single-name CDS. Add a separate adapter to ingest valuations from a public pricing implementation. | Publish coverage by currency, product and tenor. Retain explicit missingness and censoring. Compare EAD on matched books with fixed netting and collateral terms. |

CCP capital, local regulatory overlays, RWA, CVA and pricing can consume the exposure outputs when an identified use case warrants a separate implementation.
