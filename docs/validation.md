# Numerical validation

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

Run `python scripts/validate_collateral.py -v` from the installed checkout.
The checks include sovereign rating and maturity buckets, FX mismatch,
different horizons, bank-posted and segregated positions, binding caps,
input validity, workbook hashes and conversion of every demo netting set
from scalar to itemised cash. Cash migration preserves all netting-set
EADs across the base, MPOR and received-VM scenarios.
See [reproduction commands](../README.md#reproduce-the-collateral-study).

## Margin agreement checks

Run `python scripts/validate_agreements.py -v`. Eight checks cover seven matched cases, the MPOR dispute floor, a binding cap, collateral allocation across three sets, incomplete or duplicate membership, cross-counterparty links, inventory parity and workbook hashes. Analytical comparisons use seven decimal places in USD on these small deterministic cases.

For a one-year USD swap, each million of notional contributes $10^6(1-e^{-0.05})/0.05$ times 0.5% before maturity weighting, or **USD 4,877.06**. The USD 12m payer and USD 4m receiver have signed marks of +120,000 and −40,000.

| Calculation | Independent reconciliation in USD |
|---|---|
| Same effective MPOR | Net 8 million units times 0.30 gives PFE 11,704.94. RC is 80,000 less 60,000. |
| Different effective MPOR | Weight 12 by 0.30 and 4 by 0.424264, then add magnitudes. PFE rises to 25,834.05. |
| Shared receipt of 60,000 | RC is 120,000 less 60,000. Only the positive set receives collateral. Its multiplier is one. The negative set retains a mark of −40,000 against an add-on of 19,508.23. Combined PFE is 65,799.01. |
| Shared posting of 20,000 | The negative set absorbs the posting, leaving −20,000 for its multiplier. RC remains 120,000. |
| Shared posting of 60,000 | The excess 20,000 increases RC to 140,000. Both multipliers are one. PFE equals the full 78,032.92 add-on. |

The two-agreement presets receive 80,000 and post 20,000. The single and mixed presets receive 60,000. Cash is in USD and thresholds and transfer amounts are zero in the seven presets. The checks use full precision before rounding. These are analytical fixtures, separate from the published CRE99 comparisons and the planned second implementation.
