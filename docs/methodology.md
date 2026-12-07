# Basel CRE52 methodology

The engine implements the [Basel CRE52 consolidated text effective 1 January 2023](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/52/inforce/2023-01-01/published/2020-06-05), including its published clarifications. It uses the supervisory factors, volatilities, and correlations in Table 2.

## From trades to exposure

For each supported trade or option component, effective notional is $D_i = d_i \delta_i MF_i$. The engine reconciles signed $D_i$ inside each permitted hedging set and sums the resulting asset-class add-ons. The original trade supplies its market value once, even when several components contribute to the add-on.

| Rule | Implementation |
|---|---|
| CRE52.31–.37 | Trade timing and adjusted notional. Rates and credit use reporting notional times supervisory duration. The duration floor is $10/250$ years. FX uses the converted foreign leg, or the larger converted leg if both are foreign. Equity and commodity use quantity times unit price in reporting currency. |
| CRE52.38–.43 | Positive delta denotes exposure that gains as the primary factor rises. Pay-fixed and buy-protection are positive under the floating-rate and CDS-spread conventions. A bought payer swaption is a call on the relevant forward swap rate. A bought receiver swaption is a put. Rate options can use a common shift for the currency. |
| CRE52.41 | Tranche delta uses the attachment and detachment points. For the $n$th default in a pool of $m$ names the boundaries are $(n-1)/m$ and $n/m$. |
| CRE52.42–.43 | Cash digitals use a same-type collar at 95% and 105% of strike, with put/call leg orientation determined by the payoff. The effective notional is capped at payout divided by supervisory factor after applying the maturity factor. Cap and floor periods use expiry at the period start, the reference end for duration, and the payment date for trade maturity. |
| CRE52.45–.47 | Rates hedge by currency and FX by canonical currency pair. A distinct ordered rate-index pair identifies each basis hedging set. Its factor is halved. Volatility and variance positions use separate hedging sets with five times the regular factor. |
| CRE52.48–.52 | Unmargined $MF = \sqrt{\max(10/250,\min(M,1))}$. Margined $MF = 1.5\sqrt{MPOR/250}$. MPOR takes the higher of the estimate and the supervisory floor. The floor accounts for re-margining frequency, more than 5,000 non-cleared trades, illiquidity or replacement risk, and qualifying disputes. |
| CRE52.55–.72 | Rates sum within the three end-date buckets and use the 70%/70%/30% inter-bucket correlations. FX takes the absolute net effective notional for each pair. Credit, equity and commodity use the prescribed single-factor formula inside each hedging set. |

A quoted FX option price is expressed in units of the second currency per unit of the first. The sign of each trade is converted to the canonical pair after the supervisory delta is computed in the quoted orientation. Basis direction follows the same principle with the first and second rate indices. Volatility and variance trades take contractual notional as quantity and the referenced volatility or variance as the unit price, in compatible units.

## Cash margin and caps

Let $V$ be the sum of original market values and $C$ be eligible net cash collateral. In this scope $C$ is signed NICA plus signed VM. Received collateral is positive. NICA is supplied as an eligible amount, with segregated cash posted by the bank already excluded.

- **Unmargined replacement cost** is `max(V - C, 0)`. An agreement under which only the bank posts VM is treated as unmargined. Its posted VM enters $C$ with a negative sign.
- **Margined replacement cost** is `max(V - C, threshold + minimum transfer - NICA, 0)`.
- **PFE** is aggregate add-on times the CRE52.23 multiplier. With floor $f=0.05$ and positive add-on $A$, the multiplier is $\min(1,f+(1-f)\exp((V-C)/(2(1-f)A)))$. A zero add-on gives zero PFE and a reported multiplier of one.
- **EAD** is $1.4(RC+PFE)$. A margined set has a second exposure calculation using unmargined maturity factors and RC with its observed eligible cash collateral held fixed. The lower EAD applies.
- **Standalone premium treatments** are explicit choices. A qualifying sold option with all premium paid upfront and no remaining counterparty obligation can have zero EAD. Sold credit protection outside netting and margin can be capped at unpaid premium from the supplied schedule (CRE52.1 FAQs). An invalid election fails input validation.

Supported margin inputs describe a single bilateral arrangement per set. Date generation, independent pricing, legal enforceability assessment, CCPs, non-cash haircuts, and jurisdiction-specific overlays are outside this calculation. Special cases such as asset-or-nothing digitals and Bermudan exercise schedules require a documented extension before use.

## Reporting

The Excel sheet `Trades` contains one row per market-value input. `Trade Exposures` has one row per risk component and exposure view. The `Subsets`, `Hedging Sets`, `Asset Classes`, and `Netting Sets` sheets follow the aggregation levels. Unmargined counterfactuals use the exposure view `unmargined_cap` and are visible alongside the base calculation. Option periods and premium cash flows have their own sheets. The run records the valuation date, currency, alpha, multiplier floor, and hashes of CLI or uploaded input files.
