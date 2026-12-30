# SA-CCR Python Engine

A bilateral derivatives portfolio can become more expensive to close out even when its marks are unchanged. This project calculates exposure at default (EAD) under the Basel standardised approach for counterparty credit risk, traces the result to individual trades and examines how market moves and collateral settlement change the exposure.

On a simulated portfolio of 4,096 trades, a ten-business-day extension to close-out raises EAD by USD 99.38 million. Halving received variation margin raises it by USD 34.01 million. The first shock changes future exposure through maturity weights. The second changes current collateral coverage and can also affect the supervisory multiplier. Both comparisons hold the original positions fixed.

[Executed analysis](notebooks/sa_ccr_analysis.ipynb) · [Install and run](#run-locally) · [Input schema](docs/input-format.md) · [Validation evidence](docs/validation.md)

## Results at a glance

| Experiment | Comparison | Finding |
|---|---|---|
| Portfolio | 64 counterparties, 82 legal sets | USD 1,721.21m base EAD after caps |
| Settlement | 13 trades, five historical windows | In March 2022 peak frozen exposure exceeded USD 10m. The peak after daily calls was USD 4.25m. |
| Simulation | Four trades, 32,768 matched paths | Using ten-day-old cash raised mean exposure from USD 21,467 to USD 166,177. |
| Independent calculation | 49 cases against a pinned implementation | 46 agreed within tolerance. All three exceptions contain a six-month swap. |

These experiments use different books. Their sizes and starting values are deliberately distinct. The portfolio measures concentration, the smaller books isolate mechanisms, and the external comparison tests individual calculations.

## Portfolio construction and data

The **4,096 trades, 64 counterparties and 82 netting sets** form a simulated portfolio. Size and tenor summaries come from 20 public DTCC reports from 1–4 December 2026, and ECB reference rates supply FX as of 4 December. Trade memberships, marks and margin balances are simulated. [Construction, filters and coverage](docs/portfolio-data.md)

The [portfolio generator](saccr/analytics/demo.py) uses a fixed seed and reported instrument families to produce repeatable scenarios. Public reporting does not reveal bilateral netting relationships. Those relationships are assumptions here. The engine accepts a separate [file contract](docs/input-format.md) for supplied positions and balances.

## From contract terms to exposure

The signed effective notional of trade component $i$ is $D_i=d_i\,\delta_i\,MF_i$.

**Scale.** For a vanilla swap with reporting-currency notional $N$, start $S$ and end $E$ in years, the engine uses

$$d_i=N\max\left(\frac{10}{250},\frac{e^{-0.05S}-e^{-0.05E}}{0.05}\right).$$

FX uses the converted foreign leg, taking the larger converted amount when both legs are foreign. Supervisory delta $\delta_i$ supplies direction for linear positions and a prescribed sensitivity for options. The [instrument conventions](docs/methodology.md) cover schedules, exercise dates and replicated payoffs.

**Horizon.** For remaining maturity $M$ in years and effective MPOR $h$ in business days,

$$MF_{\mathrm{unmargined}}=\sqrt{\max(10/250,\min(M,1))},\qquad MF_{\mathrm{margined}}=1.5\sqrt{h/250}.$$

Moving from 10 to 20 days increases the margined factor by 41.42%. The portfolio effect depends on which positions are margined, their initial horizons and any binding caps. Hedging sets determine which signed amounts offset. The engine applies asset-specific aggregation and sums the add-ons to obtain $A$.

**Current exposure.** For one ordinary margined set, let $V$ be signed market value and $C$ recognised collateral, positive when received. With threshold $TH$, minimum transfer amount $MTA$ and net independent collateral amount $NICA$,

$$RC=\max(V-C,TH+MTA-NICA,0).$$

An unmargined set uses $\max(V-C,0)$. For positive $A$, excess collateral can also reduce future exposure through the multiplier

$$PFE=A\min\left(1,0.05+0.95\exp\left(\frac{V-C}{1.90A}\right)\right).$$

Zero add-on gives zero PFE. The engine computes $1.4(RC+PFE)$ and applies caps before summing final exposures. In [CP0023-A](notebooks/sa_ccr_analysis.ipynb), the unmargined recalculation reduces USD 15.38m to USD 12.82m. That USD 2.56m difference explains why applying alpha to the portfolio component totals alone overstates final EAD.

## Portfolio stress study

On the 4,096-trade demonstration book, adding **10 business days** to the effective margin period of risk (MPOR) raises EAD by **USD 99.38m**, and **halving received variation margin** raises it by **USD 34.01m**.

![Portfolio EAD changes from the independent MPOR and received VM stresses](docs/figures/margin-stresses.png)

Both stresses use the same trades, signed marks, FX rates and netting membership. Each changes one input relative to the base. Replacement cost (RC) and potential future exposure (PFE) are component totals before caps. Amounts are in USD millions.

| Recalculation | Pre-cap RC | Pre-cap PFE | Final EAD | Δ EAD | Δ EAD % |
|---|---:|---:|---:|---:|---:|
| Base | 122.39 | 1,109.01 | 1,721.21 | 0.00 | 0.00% |
| Add 10 business days to effective MPOR on margined sets | 122.39 | 1,181.41 | 1,820.59 | +99.38 | +5.77% |
| Halve received variation margin | 143.54 | 1,112.17 | 1,755.23 | +34.01 | +1.98% |

Longer margin period of risk (MPOR) raises pre-cap PFE by USD 72.39m through the maturity factor. The variation-margin stress increases pre-cap replacement cost by USD 21.14m and also affects the PFE multiplier. Final EAD changes reflect alpha and any binding caps. Deltas use unrounded results.

## Legal sets and margin agreements

How much does legal netting change exposure at default (EAD)? On two synthetic USD swaps with **USD 60,000 net cash received**, EAD is **USD 44,386.91** under one legal set and **USD 176,118.62** when two legal sets share one margin agreement. Both the loss of close-out offsets and the change in potential future exposure (PFE) matter.

![Scaled replacement cost and potential future exposure across seven arrangements](docs/figures/agreements.png)

The one-year USD 12m pay-fixed swap has a +120,000 mark. The USD 4m receive-fixed swap has a −40,000 mark. All amounts below are USD. Positive cash represents collateral received. The first four rows use one legal set. The final three use two legal sets sharing a single agreement.

| Arrangement | Net cash | Replacement cost | PFE | Final EAD |
|---|---:|---:|---:|---:|
| One agreement, 10 days | 60,000 | 20,000 | 11,704.94 | 44,386.91 |
| Two agreements, 10 / 10 days | 60,000 | 20,000 | 11,704.94 | 44,386.91 |
| Two agreements, 10 / 20 days | 60,000 | 20,000 | 25,834.05 | 64,167.67 |
| Receive-fixed swap uncovered | 60,000 | 20,000 | 37,065.64 | 79,891.89 |
| Shared, received | 60,000 | 60,000 | 65,799.01 | 176,118.62 |
| Shared, posted | −20,000 | 120,000 | 70,304.57 | 266,426.40 |
| Shared, excess posted | −60,000 | 140,000 | 78,032.92 | 305,246.09 |

**Why the first two rows match.** Trades with the same effective margin period of risk (MPOR) still hedge within one legal set. Moving the second agreement to 20 business days separates the add-ons. The change raises EAD by USD 19,780.75 with replacement cost unchanged.

**Why the fifth row jumps.** The negative mark no longer reduces the positive mark at close-out. Each legal set also uses an unmargined add-on and its own multiplier. The shared balance enters replacement cost once. [Allocation policy](docs/methodology.md#margin-agreements) · [Hand checks](docs/validation.md#margin-agreement-checks) · [Input files](docs/input-format.md#explicit-agreement-books)

## Matched collateral study

On a fixed USD interest-rate swap, replacing USD 1m of cash variation margin with the same gross value of eligible bonds raises exposure at default (EAD) by **USD 28,000** for a USD bond and **USD 140,000** for an EUR bond. The difference comes from supervisory security and FX haircuts.

![Final EAD in USD for matched cash, USD sovereign bond and EUR sovereign bond collateral](docs/figures/collateral-comparison.png)

Each case has one synthetic one-year USD 10m swap, a USD 1.1m mark, the same two-way agreement and a 10-business-day margin period of risk (MPOR). The two bonds have AAA ratings and two years of residual maturity. The EUR bond's gross value is converted at a fixed synthetic rate of USD 1.25 per EUR.

| Received collateral | Gross (USD) | Applied haircut | Recognised (USD) | RC (USD) | PFE (USD) | Final EAD (USD) |
|---|---:|---:|---:|---:|---:|---:|
| USD cash | 1,000,000 | 0% | 1,000,000 | 100,000 | 14,631.17 | 160,483.64 |
| USD sovereign bond | 1,000,000 | 2% | 980,000 | 120,000 | 14,631.17 | 188,483.64 |
| EUR sovereign bond | 1,000,000 | 10% | 900,000 | 200,000 | 14,631.17 | 300,483.64 |

The multiplier is one and the unmargined cap is nonbinding in all three cases. The bond haircut therefore increases replacement cost (RC) while potential future exposure (PFE) stays fixed. The workbook shows how collateral is revalued for the unmargined cap. [Hand calculation](docs/validation.md#collateral-inventory-checks)

## How contract terms change exposure

A Bermudan swaption and a European swaption both expire in year 4 and have a supervisory delta of **0.691462**. Yet the Bermudan produces **USD 162,950** of exposure at default (EAD), compared with **USD 60,338** for the European. The first exercise date changes the duration used for the add-on.

![Three physically settled USD payer swaptions with the same swap end and different first and last exercises](docs/figures/swaptions.png)

These synthetic payer swaptions share USD 8m principal, a 4% underlying rate, a 4% strike and physical settlement. The Bermudan permits annual exercise in years 1 through 4. Its duration matches the early European and its delta matches the late European. Zero marks and collateral isolate the effect of the contract terms.

| Exercise opportunity | Swap start | Last exercise | Swap end | Delta | EAD (USD) |
|---|---:|---:|---:|---:|---:|
| European, early | 1 | 1 | 6 | 0.598706 | 141,091.46 |
| European, late | 4 | 4 | 6 | 0.691462 | 60,338.42 |
| Bermudan | 1 | 4 | 6 | 0.691462 | 162,950.42 |

### Why the principal schedule matters

![Five-year swaps and CDS, with the first principal lasting one year and each subsequent amount lasting two years](docs/figures/notionals.png)

All three principal profiles have an arithmetic mean of USD 8m. Weighting by interval length gives **USD 7.2m, 8m and 8.8m**. Relative to level principal, the amortising and accreting profiles change EAD by −10% and +10% for both swaps and single-name CDS.

The [15-trade study](saccr/analytics/instruments.py) also compares equity option exercise styles and decomposes asset-or-nothing calls and puts. A [separate numerical calculation](docs/validation.md#numerical-instrument-reference) agrees on **61 of 61 stages** across the 15 fixtures. [Input schema](docs/input-format.md#scheduled-principal-and-exercise) · [Payoff identities](docs/methodology.md#contract-schedules-and-exercise) · [Validation](docs/validation.md#instrument-lifecycle-checks)

## EUR curve sensitivity

Raising a flat curve from 3% to 4% increases exposure at default (EAD) from **EUR 0.91m to EUR 5.39m** on 24 synthetic swaps. The supervisory add-on stays at EUR 548,309. The higher trade values increase replacement cost and remove the discount to potential future exposure.

![Exposure by flat EUR curve, split into scaled replacement cost and potential future exposure](docs/figures/curves.png)

| Curve | Net mark | Replacement cost | PFE | Final EAD | Change from 3% |
|---|---:|---:|---:|---:|---:|
| 2% | −4,822,223 | 403,591 | 44,551 | 627,398 | −281,109 |
| 3% | −453,037 | 435,931 | 213,002 | 908,507 | 0 |
| 4% | 3,604,895 | 3,304,895 | 548,309 | 5,394,486 | +4,485,979 |

Amounts are EUR, rounded after aggregation. [QuantLib](research/price_swaps.py) values the same trades on each curve. A discounted cash-flow check reconciles all 72 marks. Four legal sets keep their original collateral. At 2%, the negative portfolio mark hides positive exposure in individual sets.

## Valuation and EAD attribution

On a synthetic two-date book covering five asset classes, EAD rose from **USD 6.55m to USD 10.16m** with collateral frozen. Replaying daily variation margin brought closing EAD down to **USD 4.58m**. The margin response reversed the direction of the change.

![USD exposure bridge from opening contracts through market moves and daily margin calls](docs/figures/attribution.png)

| Step | Change in USD | EAD in USD |
|---|---:|---:|
| Opening, 7 December 2026 | | 6,546,898.83 |
| Retire short FX forward and roll survivors | −37,117.73 | 6,509,781.10 |
| Add oil call | +2,173,775.02 | 8,683,556.12 |
| Reassign FX forward within counterparty A | +506.37 | 8,684,062.49 |
| Seven market moves | +1,477,746.75 | 10,161,809.24 |
| Replay cash calls through 11 December | −5,584,858.17 | 4,576,951.08 |

The oil shock reduces EAD by USD 2.43m after the equity rally, against USD 2.13m in isolation. Exact Shapley attribution averages the incremental oil effect over every ordering and assigns a USD 2.34m reduction. The seven market contributions reconcile to the same USD 1.48m increase across 128 market subsets. The lifecycle and collateral steps retain their stated order.

The experiment uses discounted cash flows, Black and Bachelier options and a quarterly default model. Independent discounted legs and numerical payoff integration reproduce all 28 endpoint marks within half a cent. The market path and legal changes are illustrative. [Valuation assumptions and replay commands](docs/valuation.md) · [Executed study, section 6](notebooks/sa_ccr_analysis.ipynb)

## Historical market replay

Across **263 common dates in five historical windows**, the same 13 synthetic trades produced very different cash requirements. In the 2022 window, exposure with opening collateral frozen peaked at **USD 10.05m** on 8 March. The highest exposure after same-day calls was **USD 4.25m**. These peaks occur on different dates.

![Historical EAD paths with opening cash, previous settled cash and updated balances](docs/figures/history.png)

| Window start | Dates | Time roll | Market move | Cash effect | Closing EAD |
|---|---:|---:|---:|---:|---:|
| February 2020 | 53 | −0.163 | −0.587 | −0.141 | 3.134 |
| February 2022 | 52 | −0.166 | +3.445 | −3.237 | 4.067 |
| February 2023 | 51 | −0.151 | +1.149 | −0.947 | 4.075 |
| July 2024 | 53 | −0.129 | −0.270 | +0.253 | 3.879 |
| March 2025 | 54 | −0.168 | +0.507 | −0.329 | 4.034 |

Amounts are USD millions. Opening EAD was 4.025m in each window. The 2024 reversal is instructive. Set B1 went from holding USD 888k to posting USD 1.084m. Freezing the original receipt would have left substantial excess collateral. Across the portfolio, updating balances raised closing exposure by USD 252,772 relative to frozen cash.

The study applies observed market changes and volatility and spread proxies to illustrative contracts. It uses common observation dates and assumes immediate cash settlement. [Seven data sources, limitations and rebuild commands](docs/history.md) · [Notebook section 6](notebooks/sa_ccr_analysis.ipynb) · Streamlit **Historical replay**

## Monte Carlo exposure and settlement risk

The one-year experiment follows a payer swap, an FX forward, an equity forward and bought credit protection. Each starts at zero value and survives the horizon. Daily shocks use 1,739 aligned changes from 2019 through 2025. The two-year Treasury yield and Baa spread are proxies. The rate factor follows Hull–White dynamics, spot prices follow geometric Brownian motion and log spread reverts to its long-run level. The [simulation notes](docs/simulation.md) give the contract conventions, annualised volatilities and discount bond formula.

For path $j$ and day $t$, let $V$ denote the signed net mark and $C$ the signed cash held. The exposure profile and its time average are

$$
EE_t = \frac{1}{N}\sum_{j=1}^{N}\max(V_{j,t}-C_{j,t},0), \qquad
EPE = \frac{1}{250}\sum_{t=1}^{250} EE_t.
$$

Effective EPE averages the running maximum of daily EE. Separate legal sets take the positive part before summing. The lagged experiment uses the settled balance ten business days earlier, with zero opening cash. All four treatments share path draws, which allows uncertainty to be measured on paired differences.

On the same 32,768 paths, average positive exposure rises from **USD 21,467 to USD 166,177** when the portfolio is valued against cash from ten business days earlier. The USD 144,710 increase has a paired standard error of USD 335. The benchmark follows four synthetic trades for one year.

![Expected exposure by date under separate sets, netting, daily settlement and delayed collateral](docs/figures/mc-ee.png)

| Treatment | EPE (USD) | Effective EPE | Year-end P95 | Year-end P99 | Initial SA-CCR EAD |
|---|---:|---:|---:|---:|---:|
| Separate sets | 671,762 | 671,762 | 3,845,875 | 5,786,693 | 5,224,505 |
| One netting set | 513,746 | 513,747 | 3,623,277 | 5,578,748 | 5,224,505 |
| Daily settlement | 21,467 | 23,071 | 50,000 | 65,264 | 1,672,351 |
| Ten-day gap | 166,177 | 169,324 | 744,312 | 1,117,174 | 1,672,351 |

Netting cuts simulated EPE by **23.5%**. Initial SA-CCR EAD stays unchanged because the four zero-value trades belong to different asset classes and their supervisory add-ons sum across classes. The two cash scenarios share one initial margin agreement and differ in which settled balance the simulation uses.

![Pointwise 99th percentile exposure over the first year](docs/figures/mc-p99.png)

The gap P99 comes close to the supervisory PFE of USD 1,119,537 in this run. The [benchmark notes](docs/simulation.md) explain why that agreement is incidental. Explore **Monte Carlo exposure** in the dashboard or section 7 of the [executed notebook](notebooks/sa_ccr_analysis.ipynb).

![Daily and delayed collateral at the 99th percentile](docs/figures/mc-collateral.png)

The collateralised profile flattens after the first ten days because subsequent observations compare current marks with a rolling balance. The day-250 gap P99 moved from USD 1.109m to USD 1.131m and then USD 1.117m across nested samples of 8,192, 16,384 and 32,768 paths. The EPE standard error fell from USD 827 to USD 414. That standard error describes the mean alone. The experiment does not simulate default, liquidation or wrong-way risk.

## Out-of-time distribution checks

The [six-week study](docs/market-study.md) retains **6,814,668 of 29,300,528** DTCC messages from 180 daily archives. Four weeks determine the generator. Two later weeks test its size, currency and maturity distributions. The largest miss comes from FX forwards.

![Median USD notional gap between generated samples and the two-week holdout](docs/figures/holdout.png)

The FX median falls from USD 9.13m in the fit window to USD 2.68m in the holdout. The generated median is USD 8.31m. A close tenor mix therefore provides little assurance about size. Single-name CDS also depends on the reporting population. The CFTC and SEC holdout medians are USD 55m and USD 2m respectively.

The public data describe reported flows. The EUR experiment uses a separate synthetic book. [Archive filters and coverage](docs/market-study.md#public-sample) · [Matched swap terms](docs/market-study.md#matched-eur-swaps) · [Rebuild the evidence](docs/market-study.md#reproduction)

## FX generator selection and retest

A model that weights FX trades by recent platform activity reduced the original exposure error from **+16.2% to +2.6%**. On two fresh reporting days the result reversed. The same model underestimated exposure by **30.8%**, compared with **19.9%** for the existing generator.

![Matched FX exposure errors on the original holdout and two fresh reporting days](docs/figures/retest.png)

The study compares five size models across 20 development weeks. Each model supplies sizes to the same 100 synthetic one-year forwards across ten netting sets. The reference takes its sizes from held-out transaction reports. All marks, directions and collateral terms stay fixed.

| FX size source | Replay EAD, 30 Nov–11 Dec | Retest EAD, 14–15 Dec |
|---|---:|---:|
| Observed quantiles | $59.22m | $86.04m |
| Conditional generator | $68.81m | $68.95m |
| Platform challenger | $60.78m | $59.52m |

**Decision.** Keep the conditional baseline. The platform challenger won 12 of 20 development weeks on distribution error. The fresh sample contains 1,091 reports over just two days, so neither method has established a durable advantage.

The [validation report](docs/flow-validation.md) explains how the six-month panel of 396 FX and credit archives was filtered, why a change in platform mix matters more than a change in currency-pair mix, and how to reproduce the retest. The [executed notebook](notebooks/sa_ccr_analysis.ipynb) includes rolling diagnostics, distribution overlays and quantile comparisons in section 8.

## Independent comparison

This bilateral counterparty exposure engine reproduces **all five Basel CRE99 portfolios** at published precision. A second implementation agrees on **46 of 49 matched cases**. The three exceptions involve a six-month swap. The largest difference in exposure at default (EAD) is **USD 18,533.45** against a four-year receiver.

![Contribution of supervisory duration and rates aggregation to the three EAD differences in USD](docs/figures/benchmark-gaps.png)

The engine and [sa-ccr-python](https://github.com/sa-ccr/sa-ccr-python/tree/d76684070423486a99d17268dc5b9863f31f8fc3) receive the same trade economics, marks and margin terms. Each calculation runs separately. The offline comparison reads input-hashed external results and recalculates the engine side. It covers pre-cap EAD, with no binding caps on these books.

| Test | Within tolerance | What the result establishes |
|---|---:|---|
| Published Basel checks | 15 / 15 | Replacement cost, add-on and EAD across five examples |
| External portfolio comparisons | 46 / 49 | All five examples, all 40 stress cases and one of four tenor diagnostics |
| External stage comparisons | 711 / 726 | Each six-month case differs at five stages, beginning with adjusted notional |

**Why the sign changes.** The six-month payer alone produces USD 10,558.06 less EAD in this engine. Against a four-year receiver, the smaller payer exposure weakens the hedge. Duration then adds USD 10,558.06 to the difference and bucket aggregation adds another USD 7,975.39. [Full attribution, source code links and limits](docs/validation.md#independent-implementation)

### Hedge direction and collateral

![Pre-cap EAD for 40 combinations of hedge direction, margin period and signed cash collateral](docs/figures/benchmark-stresses.png)

Each row pairs two USD 10m swaps with the same combined USD 80,000 mark. At ten business days and USD 80,000 received, changing the two-year payer to a receiver reduces EAD from **USD 154,665 to USD 100,204**. Additional collateral still lowers potential future exposure (PFE) after replacement cost reaches zero. These are synthetic sensitivities with fixed marks.

## Model scope and validation

The engine implements bilateral Basel SA-CCR with single, split and shared margin agreements under CRE52.74–.76. It accepts signed cash balances or an inventory of eligible cash and sovereign bonds under the ratings-based haircut approach. The input supplies marks, FX rates, eligible collateral and legally recognised netting. [Conventions and scope](docs/methodology.md)

| Asset class | Supported products |
|---|---|
| Rates | Fixed and scheduled principal on vanilla and basis swaps, FRAs, European and Bermudan swaptions, caps and floors |
| FX | Deliverable forwards and European, American, Bermudan and Asian options with two leg amounts |
| Credit | Fixed and scheduled single-name and index CDS, European credit options, CDO tranches and nth-to-default |
| Equity | Forwards, swaps, index swaps, European, American, Bermudan and Asian options, single-name cash and asset digitals |
| Commodities | Forwards, swaps and European, American, Bermudan and Asian options across four hedging groups |

The engine reproduces all five [Basel CRE99 worked portfolios](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/99/inforce/2023-01-01/published/2020-03-27) within the precision of their published figures. The [validation notes](docs/validation.md) give the reference totals, sign checks and exposure cap cases. [Roadmap](docs/roadmap.md)

### Additional numerical controls

Independent formula checks cover bought single-name equity calls and puts at three margin horizons. The analytical equity-forward positive exposure is USD 701,070.99 against a simulated USD 703,048.81, a difference of 0.291 standard errors. Refining the analytical covariance grid from 250 to 1,000 steps changes the reference by less than one cent. This control isolates the equity calculation. It cannot establish the accuracy of the joint tail or the proxy spread process.

## Implementation and performance

Portfolio inputs are parsed once into typed contracts. The engine expands schedules into signed components and calculates legal-set exposures. Scenario runs retain the original book and the changed assumption. Reporting consumes these same results for the notebook, workbook and dashboard. The Monte Carlo experiment vectorises over paths and keeps a rolling cash history while accumulating daily means.

Measured in separate Linux x86-64 processes using Python 3.11.18 on a shared Xeon Platinum 8573C host. Each book uses seed 20261204 and 100 trades per counterparty. Times cover three consecutive engine evaluations, excluding generation, input parsing and Excel. Peak resident memory includes generation and the interpreter. Each repeated EAD total agreed exactly within its book.

| Trades | Median seconds | Range in seconds | Peak MiB |
|---:|---:|---:|---:|
| 100 | 0.011 | 0.009–0.012 | 21.2 |
| 1,000 | 0.034 | 0.033–0.044 | 23.9 |
| 10,000 | 0.567 | 0.532–0.596 | 55.7 |
| 100,000 | 4.696 | 4.456–7.467 | 365.3 |

These are observed single-host timings. The spread at 100,000 trades makes extrapolation to another machine unreliable. Run `python -m research.scaling` on macOS or Linux to measure the local workload.

## Working with the dashboard

| Workspace | Use it to |
|---|---|
| Portfolio Exposure | Load the default or uploaded book, rank counterparties, inspect components and export the audit. Choose Margin agreements for the separate legal arrangements. |
| Scenario Analysis | Compare MPOR and cash shocks on the active book. Valuation attribution and instrument experiments use their own fixed contracts. |
| Exposure Dynamics | Choose a historical window or simulate a four-trade portfolio. Switch to collateralised profiles to inspect residual tail risk. |
| Model Validation | Inspect reference discrepancies, market coverage and the FX retest. |

## Run locally

From the repository root, create the named Conda environment. Select the same sa-ccr interpreter and kernel in VS Code.

~~~bash
conda env create -f environment.yml
conda activate sa-ccr
~~~

Run either interface from the same environment.

~~~bash
python -m streamlit run scripts/dashboard.py
python -m jupyterlab notebooks/sa_ccr_analysis.ipynb
~~~

The same environment provides the terminal commands below. Use `saccr --verbose calculate` with the same arguments to log run settings to stderr.

### Reproduce the portfolio stresses

~~~bash
saccr demo --output-dir scratch/demo
python scripts/portfolio_sensitivity.py --portfolio scratch/demo
saccr calculate --portfolio scratch/demo --output scratch/demo-audit.xlsx
saccr calculate --portfolio scratch/demo --scenario mpor --mpor-days 10 --output scratch/mpor-audit.xlsx
~~~

The generator uses seed **20261204** by default. The demo and audits run offline after installation. The notebook extra includes the renderer used to regenerate the portfolio stress figure.

~~~bash
python scripts/portfolio_sensitivity.py --portfolio scratch/demo --figure docs/figures/margin-stresses.png
~~~

## Reproduction and checks

~~~bash
python -m unittest discover -v
python scripts/compare_engines.py --audit scratch/benchmark.xlsx
python scripts/instrument_study.py --audit scratch/instruments.xlsx
python scripts/market_study.py --audit scratch/market.xlsx
python scripts/flow_study.py --audit scratch/validation.xlsx
python scripts/exhibits.py
~~~

The bundled studies run offline. See the [study commands](docs/reproduction.md), [input format](docs/input-format.md) and [public archive procedure](docs/flow-validation.md#reproduction).

## Repository guide

| Location | Responsibility |
|---|---|
| [Core](saccr/core/) | Domain rules, trade transformations, aggregation and exposure caps |
| [Collateral](saccr/collateral/) | Legal membership, margin agreements and collateral recognition |
| [Analytics](saccr/analytics/) | Portfolio generation, matched experiments, scenarios and mark studies |
| [Validation](saccr/validation/) and [data](saccr/data/) | Comparison logic and packaged evidence |
| [Reporting](saccr/reporting/) and [dashboard](saccr/dashboard/) | File contracts, tables, figures, Excel exports and interactive pages |
| [Scripts](scripts/) and [tests](scripts/tests/) | Command entry points and discoverable regression suites |
| [Research](research/) | Archive processing and independent reference calculations |
| [Notebook](notebooks/sa_ccr_analysis.ipynb) and [documentation](docs/) | Worked analysis, input conventions and supporting evidence |

## References

- [Basel CRE52, standardised counterparty credit risk](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/52/inforce/2023-01-01/published/2020-06-05)
- [Basel CRE99, worked examples](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/99/inforce/2023-01-01/published/2020-03-27)
- [DTCC and ECB selection and transformations](docs/portfolio-data.md) and [historical market series](docs/history.md)
- [External implementation, revision and comparison tolerances](docs/validation.md)

## Author

Kartik Vij
