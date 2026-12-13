# Roadmap

Version 1.2 tests seven samples out of time, reconciles 15 instrument fixtures numerically and reprices a matched EUR swap book. [Data, findings and reproduction](market-study.md)

Version 1.1 adds contractual principal schedules, Bermudan swaptions, single-payment exercise styles and single-name asset digitals. The [instrument study](../README.md#how-contract-terms-change-exposure) holds marks fixed to isolate the exposure mechanics. [Analytical checks](validation.md#instrument-lifecycle-checks)

Version 1.0 compares five CRE99 books, 40 margin stresses and four tenor diagnostics with a pinned external implementation. The [comparison](validation.md#independent-implementation) retains the three six-month exceptions and their attribution. External coverage is limited to the matched product and collateral conventions.

Version 0.4 covers several margin agreements within a legal netting set and one agreement across complete legal sets. The [seven matched cases](../README.md#legal-sets-and-margin-agreements) reconcile RC, add-ons, multipliers and collateral. [Agreement checks](validation.md#margin-agreement-checks) · [Collateral checks](validation.md#collateral-inventory-checks)

## Open validation questions

- Does the FX size shift persist across rolling windows, currency pairs and censoring regimes?
- Can another benchmark resolve the three short-tenor discrepancies and cover margined option portfolios?
- How much does the fixed-collateral result change when margin calls follow the curve shock?

CCP capital, local regulatory overlays, RWA and CVA remain outside the bilateral engine.
