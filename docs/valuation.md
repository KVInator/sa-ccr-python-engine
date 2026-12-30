# Valuation and EAD attribution

The case follows 14 live positions on each of two dates, 7 and 11 December 2026. The two counterparties each have two enforceable bilateral sets. All levels, balances and terms are synthetic. The experiment isolates mechanics and makes no claim about historical performance. The larger demo continues to use supplied marks.

## Cash flows and prices

Time rolls in ACT/365 fractions against fixed year offsets. USD discounts use $D(t)=\exp[-t(0.035+p+b(t-1))]$. Parallel shift $p$ moves from zero to 50 bp and slope $b$ from zero to 30 bp per year. Market levels interpolate linearly over four business days. No intermediate coupon dates fall inside the window.

| Contracts | USD valuation conventions |
|---|---|
| IRS and OIS | USD 10m payer, start 0.5y, end 2y, semiannual 3.8% fixed. IRS projection adds 20 bp to discount zero rates. OIS uses the discount curve for both legs and maps to an IRS for exposure. |
| FRA | First IRS period settled at reset with the simple forward denominator. |
| Cap and floor | Three purchased half-year options on the IRS forwards. Bachelier normal vol is 1% rising to 1.25% in absolute rate units. |
| Swaption | Physical European payer on the same swap. Black valuation uses the forward swap rate and discounted annuity. |
| FX | Long EUR 10m against USD 11.2m. EUR/USD falls from 1.10 to 1.045 with a flat 2% foreign rate. A second forward expires on day two. |
| Equity and oil | 100,000 shares and 10m/70 barrels. Spots move from 100 to 108 and 70 to 63, strikes 102 and 72. Net yields are 1.5% and −1%. |
| CDS and index proxy | USD 10m protection purchases. Flat hazard equals spread divided by 60% loss given default. Spread rises from 120 to 180 bp. Quarterly 120 bp premiums on survival and quarter-end default payments. Dirty values omit accrual on default. The index uses a homogeneous proxy. |

FX, equity and oil each have a two-year forward and purchased European call. The oil call enters on day three. For prepaid spot $P=S e^{-qT}$ the forward mark per unit is $P-KD(T)$. Calls use Black prices on $P/D(T)$ with volatility rising from 20% to 25%, also used for the swaption. Supervisory volatility remains separate.

## Reconciliation

Remove the expiring forward at opening terms, roll survivors, insert the oil call, then move the two-year FX forward from A1 into A2 under an assumed legal reassignment on day three. Apply parallel, slope, FX, equity, oil, volatility and spread shocks in that order. Each stage recalculates the entire portfolio. Compare the results with isolated shocks and exact Shapley contributions across every subset of the seven factors. Shapley allocates market interactions conditional on the closing contracts and frozen VM. Lifecycle, legal and collateral interactions remain order dependent.

The replay starts with signed cash of −100k, 200k, zero and 1.5m USD in A1 through B2. On each scheduled call date target signed cash equals the signed excess of absolute mark over 50k. Transfer the full difference if it reaches 25k in magnitude. Assume immediate settlement, no interest, no disputes and no independent amount. A change of call interval also changes the regulatory remargining input. Compare frozen and replayed results within each interval to isolate cash. The final change measures exposure, not trading profit. No individual trade receives an additive allocation of netted EAD.

## Reproduction

Run from the installed checkout with research dependencies for reference checks.

~~~bash
python scripts/attribution.py --frequency 1 --audit scratch/attribution.xlsx
python -m unittest scripts.tests.test_attribution -v
~~~

The Run sheet identifies the call interval, effective MPOR and currency. The six analytical sheets retain the bridge, market allocations, set components, USD trade marks, margin ledger and daily market levels. Section 12 of the notebook and the Valuation and attribution page use the same study. The independent [reference](../research/verify_marks.py) reconstructs discounted legs and integrates option payoffs against a standard Gaussian density out to twelve standard deviations. Each endpoint mark must agree within half a cent. This tests implementation under matched assumptions. It does not validate the assumed market levels or replace the separate [regulatory comparison](validation.md).
