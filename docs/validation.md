# Numerical validation

See the [empirical validation report](flow-validation.md) for distribution drift, model selection and matched exposure retests.

## Independent implementation

The [external calculator](https://github.com/sa-ccr/sa-ccr-python/tree/d76684070423486a99d17268dc5b9863f31f8fc3) is a separate open-source prototype. It supplies a second implementation for comparison. The [Basel rules and FAQs](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/52/inforce/2023-01-01/published/2020-06-05) and the published CRE99 examples provide the primary reference.

### Matched inputs and scope

The [case definitions](../saccr/validation/benchmark_cases.py) create separate single-set portfolios. Both calculations take the same terms, marks, direction, notional, reference entity, maturity and option economics. The [adapter](../research/capture_reference.py) runs the external trade, CSA, add-on, RC, PFE and EAD methods in a separate Python process. It bypasses the upstream example runner. No upstream source is vendored or patched.

- **CRE99.** Values in thousands are scaled to USD. EUR hedge labels are retained with a unit translation factor because the stated notionals are already USD equivalents. The effective date of the Basel text is a run label. It carries no market observation. The bought receiver swaption maps to a purchased put. The oil forwards share one crude-oil type. Quantity times a synthetic unit price of one reproduces the stated commodity notionals. The fifth book has USD 50,000 VM and 150,000 independent collateral, giving 200,000 in total.
- **Stress grid.** Two USD 10m swaps have fixed marks of +120,000 and −40,000. A seven-year payer faces a two-year payer or receiver. Remargin intervals of 1, 5, 11 and 31 business days produce effective MPORs of 10, 14, 20 and 40 days. Signed VM takes −50,000, 0, 80,000, 120,000 or 250,000. No threshold, MTA or independent amount applies. Holding marks constant isolates add-on and collateral mechanics.
- **Boundary checks.** The one-year payer against a four-year receiver checks the exact lower boundary of the middle bucket. The six-month payer runs alone and against four- and seven-year receivers. Each trade has USD 10m notional and zero mark. All four cases are unmargined.

The comparison covers pre-cap EAD because the external functions used here do not apply an unmargined ceiling. The audit also records the engine's final EAD. No cap binds on the 49 books. The exercise does not independently benchmark the full demo, FX, equities, premium elections, collateral haircuts or agreement hierarchies. [Separate agreement checks](#margin-agreement-checks) and [inventory checks](#collateral-inventory-checks) cover the latter two.

### Acceptance and results

A case matches only if every stage matches. Each original trade contributes adjusted notional, supervisory delta, maturity factor and signed effective notional. Each set contributes unsecured value, RC, aggregate add-on, multiplier, PFE and pre-cap EAD. The external multiplier is recovered as PFE divided by the positive add-on. Absolute tolerances of USD 0.000001 and 0.000000000001 for dimensionless values accommodate floating-point order and normal CDF differences on these books. These limits are separate from CRE99 display precision.

| Family | Cases matched | Explanation |
|---|---:|---|
| CRE99 | 5/5 | All 15 additional published RC, add-on and EAD checks pass. |
| Margin stresses | 40/40 | Maximum absolute EAD gap below USD 0.000001. |
| Tenor diagnostics | 1/4 | The one-year pair agrees. Three six-month cases differ. |

Across 726 paired values, 711 agree. Each short-tenor case differs at five stages covering adjusted and effective notional on the front swap, the aggregate add-on, PFE and EAD. Marks, RC, deltas, maturity factors and multipliers agree. The result is deterministic coverage of selected contracts, not an estimated accuracy rate.

### Attribution of the three exceptions

The external [duration property](https://github.com/sa-ccr/sa-ccr-python/blob/d76684070423486a99d17268dc5b9863f31f8fc3/Trade.py) uses the square root of end time below one year. The engine follows CRE52.34 and uses exponential supervisory duration. At six months and zero start, duration is approximately 0.4938 versus 0.7071 externally. Both then apply the same maturity factor of 0.7071.

The external [rates aggregation](https://github.com/sa-ccr/sa-ccr-python/blob/d76684070423486a99d17268dc5b9863f31f8fc3/CalcAddon.py) repeats the first/second bucket cross product in the final term. This implies correlations of 1 for buckets 1/2 and 0 for 1/3. The engine uses 0.7 and 0.3 respectively. A separate two-trade calculation reconstructs both endpoints. The bridge first substitutes the engine duration while holding the external aggregation fixed, then changes aggregation. Reversing this order changes the split.

| Case (USD) | External | Duration effect | Aggregation effect | Engine | Engine less external |
|---|---:|---:|---:|---:|---:|
| Six months alone | 35,000.00 | −10,558.06 | 0.00 | 24,441.94 | −10,558.06 |
| Against four years | 218,776.95 | +10,558.06 | +7,975.39 | 237,310.40 | +18,533.45 |
| Against seven years | 414,915.51 | −756.98 | −7,385.66 | 406,772.88 | −8,142.63 |

The one-year boundary also exposed an engine defect. Assigning exactly one year to the middle bucket corrected the classification. All 82 netting-set EADs in each of the three demo scenarios were unchanged after the correction.

### Reproduce the comparison

The ordinary run needs only the base installation. The [frozen results](../saccr/data/reference.json) store the upstream revision, per-case input digest and external values. Each digest covers sorted input filenames followed by a null byte and the SHA-256 digest of the corresponding canonical file bytes. A mismatch stops comparison. The workbook contains run provenance, matched cases, all stages, published checks, attribution, trade inputs, terms and FX.

~~~bash
python scripts/compare_engines.py --audit scratch/benchmark.xlsx
python -m scripts.tests.test_benchmarks -v
python -m scripts.tests.test_agreements -v
python -m scripts.tests.test_collateral -v
~~~

The comparison exits nonzero on a failed published check or any change to the expected exception set. Add `--strict` to require zero external differences beyond tolerance. That command exits 1 on the published snapshot. The regression suite also checks bucket boundaries, a separate orthogonal calculation, stress ordering, premium elections, stale inputs and workbook hashes.

A fresh external capture requires Git, the optional comparison dependencies and a local clone. The adapter extracts only the required files from the pinned revision into a temporary directory. The measured environment used Python 3.12.16, pandas 2.3.3, NumPy 2.5.5 and SciPy 1.18.1. Older Python versions may resolve different compatible versions.

~~~bash
git clone https://github.com/sa-ccr/sa-ccr-python.git scratch/sa-ccr-python
python -m research.capture_reference scratch/sa-ccr-python scratch/reference.json
python scripts/compare_engines.py --reference scratch/reference.json --audit scratch/fresh.xlsx --figures docs/figures
~~~

## Published CRE99 portfolios

The benchmark uses the five sample portfolios in [Basel CRE99.20–.97](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/99/inforce/2023-01-01/published/2020-03-27). All calculations use unrounded inputs and internal results. The source displays final EAD and aggregate add-on in USD thousands, so the acceptance tolerance for those displayed values is USD 500. Replacement cost is checked exactly. The reference figures come from the BIS examples and the calculated column is reproduced by the engine.

| CRE99 example | Calculated RC (USD) | Calculated add-on (USD) | Calculated EAD (USD) | Published EAD (USD) |
|---|---:|---:|---:|---:|
| 1. Unmargined rates | 60,000 | 346,764.39 | 569,470.14 | 569,000 |
| 2. Unmargined credit | 0 | 282,128.83 | 381,238.32 | 381,000 |
| 3. Unmargined commodities | 20,000 | 3,841,154.27 | 5,405,615.98 | 5,406,000 |
| 4. Unmargined rates and credit | 40,000 | 628,893.22 | 936,450.51 | 936,000 |
| 5. Weekly-margined rates and commodities | 0 | 1,400,962.38 | 1,879,212.63 | 1,879,000 |

The rate payer, rate receiver and purchased receiver swaption signs are checked separately. This matters because reversing both swap signs together can still pass the first portfolio's aggregate add-on. The signed trade check also verifies the credit directions. The margined benchmark also checks its 14-day MPOR, net collateral amount, multiplier and commodity add-on.

## Additional checks

- Matched linear and option exposures offset in each relevant hedging set. Reversed FX and rates basis representations aggregate with the intended sign. Different bases and volatility hedges remain separate.
- A short rates trade exercises the duration and maturity factor floors independently. One counterparty per set and valid netting eligibility are enforced before aggregation.
- Cap/floor schedules preserve both underlying end dates and payment maturities. Parent MTM reconciles exactly once. The cash digital collar is checked for both option types and both directions with a binding effective-notional ceiling.
- High replacement cost and stressed MPOR exercise the unmargined EAD cap. Invalid premium elections fail without replacing that cap. Paid and unpaid premium use separate audit rows.
- The CLI round-trips the portfolio, writes source hashes, and produces reconcilable workbook totals. A seeded run regenerates identical input bytes. Malformed data fails with the file, row and field when available.

## Exposure explorer reconciliation

The published demo reproduces the base and both independent stresses through the
shared scenario runner. The dashboard and notebook expose the same scenario
comparisons and netting-set details. The workbook Run sheet stores the hashes of
the **unshocked** inputs and the specific shock applied to that run.

For the published demo, the base case retains the original workbook's values.
Under the MPOR shock, each margined set starts from its calculated effective MPOR
and adds the requested business days. Under the VM shock, only positive VM
balances change. Re-running with zero extra days or 100% received VM reproduces
base EAD. The dashboard, notebook and CLI export equal cell values for a matched
scenario. [Reproduction commands](../README.md#reproduce-the-portfolio-stresses)


## Collateral inventory checks

The matched fixture holds one USD 10m pay-fixed swap, one year of remaining
maturity, a USD 1.1m mark and a USD 100,000 threshold. The independent check
uses decimal arithmetic. The supervisory duration is
$(1-\exp(-0.05))/0.05$. The rates factor is 0.5% and the margined maturity
factor at 10 days is 0.3. Their product with the notional gives USD 14,631.17
PFE in each case. The three recognised collateral values are USD 1m,
USD 980,000 and USD 900,000, which imply RC of USD 100,000, USD 120,000 and
USD 200,000. Applying alpha gives EAD of USD 160,483.64, USD 188,483.64
and USD 300,483.64. The unmargined cap is checked independently using a
maturity factor of 1 and a haircut scaling horizon of 259 business days.

Run `python -m scripts.tests.test_collateral -v` from the installed checkout.
The checks include sovereign rating and maturity buckets, FX mismatch,
different horizons, bank-posted and segregated positions, binding caps,
input validity, workbook hashes and conversion of every demo netting set
from scalar to itemised cash. Cash migration preserves all netting-set
EADs across the base, MPOR and received-VM scenarios.
See [reproduction commands](../README.md#reproduce-the-collateral-study).

## Margin agreement checks

Run `python -m scripts.tests.test_agreements -v`. Eight checks cover seven matched cases, the MPOR dispute floor, a binding cap, collateral allocation across three sets, incomplete or duplicate membership, cross-counterparty links, inventory parity and workbook hashes. Analytical comparisons use seven decimal places in USD on these small deterministic cases.

For a one-year USD swap, each million of notional contributes $10^6(1-e^{-0.05})/0.05$ times 0.5% before maturity weighting, or **USD 4,877.06**. The USD 12m payer and USD 4m receiver have signed marks of +120,000 and −40,000.

| Calculation | Independent reconciliation in USD |
|---|---|
| Same effective MPOR | Net 8 million units times 0.30 gives PFE 11,704.94. RC is 80,000 less 60,000. |
| Different effective MPOR | Weight 12 by 0.30 and 4 by 0.424264, then add magnitudes. PFE rises to 25,834.05. |
| Shared receipt of 60,000 | RC is 120,000 less 60,000. Only the positive set receives collateral. Its multiplier is one. The negative set retains a mark of −40,000 against an add-on of 19,508.23. Combined PFE is 65,799.01. |
| Shared posting of 20,000 | The negative set absorbs the posting, leaving −20,000 for its multiplier. RC remains 120,000. |
| Shared posting of 60,000 | The excess 20,000 increases RC to 140,000. Both multipliers are one. PFE equals the full 78,032.92 add-on. |

The two-agreement presets receive 80,000 and post 20,000. The single and mixed presets receive 60,000. Cash is in USD and thresholds and transfer amounts are zero in the seven presets. The checks use full precision before rounding. These are analytical fixtures, separate from the published CRE99 comparisons and the external comparison.

## Instrument lifecycle checks

Run `python -m scripts.tests.test_instruments -v`. The analytical checks use analytic identities and matched inputs independently of the pinned external study. The new contracts are outside that study's coverage.

- Five-year swap and BBB CDS exposure is checked against the closed-form duration and the fixed-principal equivalent. Unequal periods, forward starts, reversed row order, FX translation, basis risk and index credit are exercised. Missing, overlapping, orphaned and duplicate sources of principal must fail.
- A USD 8m physically settled Bermudan payer uses years 1 to 6 for duration and year 4 for final exercise. At a 4% strike and 4% reference rate, the delta is the standard normal CDF at 0.5. A separate normal distribution calculation checks delta across exercise styles and asset classes. Invalid endpoints, duplicates and missing opportunities fail validation.
- The asset call and put are checked on both sides of the strike, at equality and under both trade directions. The 161-price grid per option checks the collar outside the smoothing band. A short-dated example forces the cash-leg ceiling in the margined view and releases it in the unmargined view.
- The synthetic fixture has 15 trades, 17 risk components, 18 notional intervals and eight exercise dates. Input round trips, workbook hashes and explicit legal-set membership retain the same economic exposure. The default demo and the original 49-case comparison remain separate.

USD hand calculations use seven decimal places where indicated by the checks. The schedule equivalence cases require exact equality on the chosen representable principals. The cross-asset delta tests allow rounding at twelve decimal places.

### Numerical instrument reference

The [standalone reconstruction](../research/reference_instruments.py) reads CSV inputs without importing the engine. It integrates the exponential duration kernel by quadrature, samples annual principal at year midpoints and uses central differences of QuantLib Black prices with relative bumps of 0.002% and 0.001%. The asset digital combines a vanilla sensitivity with a cash collar. Input hashes bind the capture to the exported fixture.

All 61 applicable stages across 15 contracts agree within USD 0.01 or 1e-8 for delta. The largest absolute EAD difference is below USD 0.00004. The same tolerances apply to bump drift. These checks cover standalone USD trades with zero marks, no margin, at least one year remaining, annual schedule boundaries and an inactive collar ceiling. They test supervisory calculations, including the supplied Asian average. They cannot validate fair prices of exotic options or general portfolio aggregation.

The third-party 49-case comparison above remains separate. Its three six-month differences remain open. See [reproduction and matched pricing checks](market-study.md#reproduction).

## Additional analytical controls

The [independent controls](../scripts/tests/test_controls.py) use a one-year, at-the-money, bought equity option on 10,000 shares at USD 100. VM, threshold, independent collateral and mark are zero. With single-name supervisory volatility 1.2 the absolute call and put deltas are Φ(0.6) and Φ(−0.6). At each of 10, 20 and 40 business days the expected EAD equals 1.4 times USD 1m times the absolute delta times 0.32 times 1.5√(days/250). These cases isolate the margin weight without a binding ceiling. Parity checks also cover zero variance and in-, at- and out-of-the-money strikes under normal and lognormal option conventions.

The [simulation checks](../scripts/tests/test_simulation.py) compare the equity expectation using 50, 250 and 1,000 innovation steps per year. The respective USD values are 701070.99144, 701070.99037 and 701070.99033. With independent shocks the covariance term vanishes. This checks sensitivity of the analytical control only. Varying the settlement calendar would be a different experiment.

Treat the three external differences as explained exceptions. The separate six-month duration and maturity tests fix the two conventions independently. The comparison still exits unsuccessfully in strict mode so a user requiring universal agreement can detect them.
