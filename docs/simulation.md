# Monte Carlo exposure benchmark

On 2 January 2026, four at-market contracts enter a one-year simulation. Each remains live for all 250 business days. This avoids assumptions about reinvestment, intervening coupons and replacement trades. All amounts are USD. The book is separate from the 13-trade historical replay.

## Reproduce the experiment

From the repository root with the project environment activated, run

~~~bash
python -m pip install -e ".[simulation]"
mkdir -p scratch
python scripts/simulation.py --paths 32768 --seed 150 --audit scratch/simulation.xlsx
python scripts/simulation.py --independent --audit scratch/independent.xlsx
~~~

The workbook records the run, summary, profiles, paired differences, convergence and validation. The dashboard and notebook section 14 use the same calculations. The simulation runs offline using [frozen inputs](../saccr/data/exposure_fit.json). To refit, install the research extra and run the following in a clean checkout. The first command also refreshes historical replay data.

~~~bash
python -m research.history --download
python -m research.fit_exposure > scratch/exposure_fit.json
diff saccr/data/exposure_fit.json scratch/exposure_fit.json
~~~

## Market assumptions

The [fit](../research/fit_exposure.py) uses 1,739 changes between common observation dates over 2019–2025. Daily standard deviations scaled by √250 give 96.69 bp for two-year Treasury yield changes and 7.17%, 20.01% and 24.62% for log changes in USD per EUR, the S&P 500 and the Baa spread over Treasuries. These are proxies. In particular the corporate spread is a proxy for CDS spread dynamics. A Cholesky factor applies sample correlations to standardized daily Gaussian innovations.

The initial USD curve is flat at 3.5% continuously compounded. The centered Hull–White factor X starts at zero and follows an exact Ornstein–Uhlenbeck step with speed a = 0.15 and volatility σ. For remaining term u, define B(u) = (1 − exp(−au))/a and Var(Xₜ) = σ²B(2t)/2. The discount bond satisfies

$$
\log P(t,t+u)=-0.035u-B(u)[X_t+\sigma^2 B(t)^2/2]-B(u)^2\operatorname{Var}(X_t)/2.
$$

FX and equity follow geometric Brownian motion with zero arithmetic drift. Log spread mean reverts to log(0.012) at speed 0.6. Speeds, starting levels and carry assumptions are scenario choices. This combines historical dispersion with stylised valuation dynamics and makes no claim of a consistently calibrated pricing measure.

| Position | Valuation convention |
|---|---|
| $10m payer swap | Starts in year 2, ends in year 3. One annual coupon at exp(0.035) − 1. Floating leg uses the difference in discount bonds. |
| Long EUR 10m | Two-year forward at 1.10 exp(0.03) USD per EUR. Foreign rate 2%. |
| Long 100,000 shares | Two-year forward at 100 exp(0.04) per share. Dividend yield 1.5%. |
| $10m BBB protection buyer | Years 2–3, terminal settlement, loss fraction 60%. Flat hazard equals current spread divided by 0.6. Premium 0.6[exp(0.02) − 1] payable on survival. |

## What is measured

For signed portfolio value V and cash C received, positive exposure is max(V − C, 0). Separate sets sum each positive mark before aggregation. Netting sums signed marks first. Daily variation margin targets the amount outside a symmetric $50,000 threshold subject to a $25,000 minimum transfer. The gap case uses the same ledger at max(t − 10, 0), with zero opening cash. It measures stale collateral without simulating a default or a liquidation.

EE is the path mean at each date. EPE averages 250 daily closing EEs. Effective EPE first takes the running maximum of EE across dates. The displayed profile samples day 1 and every fifth day. P95 and P99 are pointwise quantiles, so they describe exposure on a given day rather than the maximum along a path.

The regulatory engine evaluates the same contracts at inception. Supervisory PFE is an add-on adjusted by a multiplier. EAD applies alpha to replacement cost plus supervisory PFE. Neither quantity targets a simulated percentile. The two margined cases share the same regulatory inputs. This exercise does not estimate default probabilities along paths, wrong-way risk, funding costs or IMM capital.

## How reliable are the differences?

Common paths allow the standard error to be computed from each path’s time-averaged difference. Netting saves $158,016 (SE $873). Daily settlement saves another $492,279 (SE $3,941). Using ten-day-old cash adds $144,710 (SE $335). Replacing fitted correlation with independence lowers netted EPE from $513,746 to $490,699 and gap EPE from $166,177 to $159,667.

| Nested paths | Gap EPE | EPE standard error | Year-end gap P99 |
|---:|---:|---:|---:|
| 8,192 | 166,362 | 827 | 1,108,630 |
| 16,384 | 166,077 | 585 | 1,130,777 |
| 32,768 | 166,177 | 414 | 1,117,174 |

Quadrupling paths roughly halves the mean’s standard error. The P99 moves by over $22,000 between the first two samples. The mean’s error estimate says nothing about precision in that tail or uncertainty in the model inputs.

The one-year equity mark is a difference of jointly lognormal terms. Its positive-part expectation gives an analytical control of $701,071 against $703,049 simulated (SE $6,800). The [tests](../scripts/tests/test_simulation.py) also compare discount bonds with QuantLib and check collateral timing. These controls cover specific calculations. They leave credit proxy quality and joint tail behaviour open for further validation.
