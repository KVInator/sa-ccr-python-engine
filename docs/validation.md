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
scenario. [Reproduction commands](../README.md#reproduce-the-case-study)
