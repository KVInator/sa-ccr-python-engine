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
| CRE52.55–.72 | Rates sum within end-date buckets below one year, one through five years inclusive, and above five years and use the 70%/70%/30% inter-bucket correlations. FX takes the absolute net effective notional for each pair. Credit, equity and commodity use the prescribed single-factor formula inside each hedging set. |

A quoted FX option price is expressed in units of the second currency per unit of the first. The sign of each trade is converted to the canonical pair after the supervisory delta is computed in the quoted orientation. Basis direction follows the same principle with the first and second rate indices. Volatility and variance trades take contractual notional as quantity and the referenced volatility or variance as the unit price, in compatible units.

## Collateral, margin and caps

Let $V$ be the sum of original trade market values and $C$ be the sum of signed recognised VM and NICA. Received collateral enters positively and posted collateral enters negatively. Scalar balances are supplied after recognition. Inventory rows are valued by exposure view.

- **Unmargined replacement cost** is `max(V - C, 0)`. An agreement under which only the bank posts VM is treated as unmargined. Its posted VM enters $C$ with a negative sign.
- **Margined replacement cost** is `max(V - C, threshold + minimum transfer - NICA, 0)`.
- **PFE** is aggregate add-on times the CRE52.23 multiplier. With floor $f=0.05$ and positive add-on $A$, the multiplier is $\min(1,f+(1-f)\exp((V-C)/(2(1-f)A)))$. A zero add-on gives zero PFE and a reported multiplier of one.
- **EAD** is $1.4(RC+PFE)$. A margined set has a second exposure calculation using unmargined maturity factors, RC and haircuts on the same collateral inventory. The lower EAD applies.
- **Standalone premium treatments** are explicit choices. A qualifying sold option with all premium paid upfront and no remaining counterparty obligation can have zero EAD. Sold credit protection outside netting and margin can be capped at unpaid premium from the supplied schedule (CRE52.1 FAQs). An invalid election fails input validation.

Date generation, independent pricing, legal enforceability assessment, CCPs, other collateral categories and jurisdiction-specific overlays are outside this calculation.

### Supervisory haircuts

For the supported ratings-based approach, the engine uses the CRE22.49 cash and sovereign schedules. An FX mismatch adds the CRE22.52 haircut of 8% at the ten-business-day reference horizon. The mismatch is against the close-out exposure currency. Conversion to reporting currency only determines the value on which the haircut is applied.

The combined haircut is the sum of security and FX haircuts scaled by $\sqrt{d/10}$, capped at 100%. The margined view takes $d$ from the effective MPOR. The unmargined and cap views use $d=N_R+10-1$, with $N_R$ set to the longest trade maturity in business days, floored at one and capped at 250. This applies the CRE52.10 FAQ through CRE22.59 using the ten-day OTC minimum. The input maturity year fractions use 250 business days per year for this scaling.

Reduce gross received collateral by the haircut and increase the absolute value of posted collateral by the haircut. The bank's posted bankruptcy-remote independent collateral has a zero contribution to NICA. Received independent collateral is eligible only to the extent established by the input assessment, including the right to seize it on default. [Basel CRE52](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/52/inforce/2023-01-01/published/2020-06-05) · [Basel CRE22](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/22/inforce/2023-01-01/published/2020-11-26)

## Reporting

The Excel sheet `Trades` contains one row per market-value input. `Trade Exposures` has one row per risk component and exposure view. The `Subsets`, `Hedging Sets`, `Asset Classes`, and `Netting Sets` sheets follow the aggregation levels. Unmargined counterfactuals use the exposure view `unmargined_cap` and are visible alongside the base calculation. Option periods and premium cash flows have their own sheets. The run records the valuation date, currency, alpha, multiplier floor, and hashes of CLI or uploaded input files.


For inventory-backed sets, the `Collateral` sheet reconciles gross market value, conversion rate, security and FX haircuts, holding period, treatment and signed recognised value. It includes the original inventory hash in `Run` and both calculation views when a cap applies to the set.

## Margin agreements

Legal membership determines which marks can offset at close-out. Variation margin (VM) coverage determines collateral ownership. The [explicit input tables](input-format.md#explicit-agreement-books) link each original trade to both. All scheduled components inherit that trade's membership.

### Several agreements within a legal set

Under CRE52.74 FAQ1 the calculation combines all marks $V$, haircut-adjusted balances $C$, thresholds, minimum transfer amounts and net independent collateral amounts (NICA) once at legal-set level.

$$
RC = \max(0, V-C, \sum_j (TH_j+MTA_j-NICA_j)).
$$

All uncovered trades form one unmargined group. Covered trades with identical effective MPOR share an add-on calculation, even across agreements. Each agreement uses the legal set's trade count for the size floor and its own margin terms. Sum group add-ons before applying one multiplier to the total. The unmargined EAD cap recombines the entire legal set and revalues its collateral over the longest maturity. A fully uncovered set uses ordinary unmargined RC and PFE.

### One agreement across legal sets

Under CRE52.75–.76 let $P$ sum the positive legal-set marks and $N$ sum absolute negative marks. Use signed collateral $C$ including VM and NICA once at agreement level.

$$
RC = \max(P-\max(C,0),0)+\max(-C-N,0).
$$

Each legal set retains an unmargined add-on. Apply its multiplier to that add-on and sum the PFEs. The calculation uses one agreement RC and one EAD. There is no separate margined set cap in this view. For collateral haircuts the engine uses the agreement MPOR with the largest constituent legal-set count for the size floor.

**Allocation policy for the multipliers.** CRE52.76 FAQ1 gives priority to marks of the same sign as collateral. The engine matches them pro rata by absolute mark. It distributes surplus receipts equally across all sets. If posting exceeds $N$, the FAQ specifies unit multipliers without allocation. The workbook then leaves allocations blank and retains the full posting in Balances. In all other shared cases allocations sum to signed collateral within floating-point tolerance. Other permitted choices for surplus receipts can change PFE.

The Exposure sheet contains governing totals. PFE groups shows group contributions with the common multiplier for a single legal set or individual multipliers for a shared agreement. Coverage links each trade to its group. Balances and Collateral separate actual recognition from cap valuations. The latter are counterfactual and must never be added to actual collateral.

## Contract schedules and exercise

All times are remaining year fractions from the valuation date. The engine consumes marks, dates and price inputs. It does not generate exercise decisions, price optionality or infer calendar schedules.

### Variable principal

CRE52.37(2) calls for a time-weighted average for contractual changes in rates and credit principal. The supported linear trades use a piecewise constant remaining profile over the referenced interval $[S,E]$. For a forward start, the calculation excludes the waiting period before the first accrual. Each amount is positive and denominated in trade currency.

$$
\bar N = \frac{\sum_j N_j (e_j-s_j)}{E-S}
$$

The engine converts the average to reporting currency and applies supervisory duration once across the entire interval. Each swap or CDS remains a single risk component with a single mark. Caplets and floorlets continue to use their own period-specific notionals and exercise dates. Market-driven changes in FX or equity value are outside this averaging rule.

### Exercise rights

CRE52.42(1) uses the final allowed exercise time $T$ in supervisory delta. American exercise is continuous through expiry. A Bermudan has a finite set of exercise opportunities, with one possible exercise. An Asian call or put uses the supplied current value of the contractual average as the delta price. The standard notional inputs remain separate. Equal supervisory deltas do not imply equal option values.

For Bermudan swaptions, CRE52.42(2) takes $S$ from the first exercise and $E$ from the underlying swap end. The last exercise supplies $T$. Physical delivery leaves exposure until $M=E$. Cash settlement at final exercise uses $M=T$. The implementation takes one strike and one underlying rate. It excludes exercise-dependent strikes, settlement lags and multiple simultaneous exercises.

### Equity asset digitals

For $Q$ shares, terminal price $X$ and strike $K$, a purchased asset call pays $QX$ above the strike. A purchased asset put pays $QX$ below it. Both pay zero exactly at the strike under the strict convention used here.

$$
QX\mathbf{1}_{X>K} = Q(X-K)^+ + QK\mathbf{1}_{X>K}
$$

$$
QX\mathbf{1}_{X<K} = QK\mathbf{1}_{X<K} - Q(K-X)^+
$$

The implementation uses these payoff identities as a modelling convention under CRE52.1 FAQ3 and CRE52.42(3)–(4). Basel specifies the digital collar and component treatment. The asset decomposition is an application of those rules. Selling reverses both signs. The vanilla leg uses the share notional. The strike-sized cash leg uses a 95% to 105% collar, with its effective notional capped in absolute value by the reporting-currency cash payout divided by the supervisory factor after maturity weighting. The two signed contributions aggregate under the same equity reference. The parent mark enters RC once.

The collar approximates the discontinuity inside the strike band. The exact payoff identities hold everywhere, including the strike. The dashboard and notebook show the payoff approximation before the regulatory cap. The Trade Exposures sheet shows the two risk components and the applied ceiling.
