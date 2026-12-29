# SA-CCR Python Engine

A bilateral Basel SA-CCR engine for rates, FX, credit, equity and commodity derivatives. It traces trade economics through supervisory add-ons, collateral and legal netting to final exposure.

[Run locally](#run-locally) · [Dashboard](scripts/dashboard.py) · [Executed notebook](notebooks/sa_ccr_analysis.ipynb) · [Methodology](docs/methodology.md) · [Reproduce the benchmark](docs/validation.md#reproduce-the-comparison)

## Would a better fit improve exposure accuracy?

A model that weights FX trades by recent platform activity reduced the original exposure error from **+16.2% to +2.6%**. On two fresh reporting days the result reversed. The same model underestimated exposure by **30.8%**, compared with **19.9%** for the existing generator.

![Matched FX exposure errors on the original holdout and two fresh reporting days](docs/figures/retest.png)

The study compares five size models across 20 development weeks. Each model supplies sizes to the same 100 synthetic one-year forwards across ten netting sets. The reference takes its sizes from held-out transaction reports. All marks, directions and collateral terms stay fixed.

| FX size source | Replay EAD, 30 Nov–11 Dec | Retest EAD, 14–15 Dec |
|---|---:|---:|
| Observed quantiles | $59.22m | $86.04m |
| Conditional generator | $68.81m | $68.95m |
| Platform challenger | $60.78m | $59.52m |

**Decision.** Keep the conditional baseline. The platform challenger won 12 of 20 development weeks on distribution error. The fresh sample contains 1,091 reports over just two days, so neither method has established a durable advantage.

The [validation report](docs/flow-validation.md) explains how the six-month panel of 396 FX and credit archives was filtered, why a change in platform mix matters more than a change in currency-pair mix, and how to reproduce the retest. The [executed notebook](notebooks/sa_ccr_analysis.ipynb) includes rolling diagnostics, distribution overlays and quantile comparisons in section 11.

## What changes when the marks move?

Raising a flat curve from 3% to 4% increases exposure at default (EAD) from **EUR 0.91m to EUR 5.39m** on 24 synthetic swaps. The supervisory add-on stays at EUR 548,309. The higher trade values increase replacement cost and remove the discount to potential future exposure.

![Exposure by flat EUR curve, split into scaled replacement cost and potential future exposure](docs/figures/curves.png)

| Curve | Net mark | Replacement cost | PFE | Final EAD | Change from 3% |
|---|---:|---:|---:|---:|---:|
| 2% | −4,822,223 | 403,591 | 44,551 | 627,398 | −281,109 |
| 3% | −453,037 | 435,931 | 213,002 | 908,507 | 0 |
| 4% | 3,604,895 | 3,304,895 | 548,309 | 5,394,486 | +4,485,979 |

Amounts are EUR, rounded after aggregation. [QuantLib](research/price_swaps.py) values the same trades on each curve. A discounted cash-flow check reconciles all 72 marks. Four legal sets keep their original collateral. At 2%, the negative portfolio mark hides positive exposure in individual sets.

## Does the public sample hold up out of time?

The [six-week study](docs/market-study.md) retains **6,814,668 of 29,300,528** DTCC messages from 180 daily archives. Four weeks determine the generator. Two later weeks test its size, currency and maturity distributions. The largest miss comes from FX forwards.

![Median USD notional gap between generated samples and the two-week holdout](docs/figures/holdout.png)

The FX median falls from USD 9.13m in the fit window to USD 2.68m in the holdout. The generated median is USD 8.31m. A close tenor mix therefore provides little assurance about size. Single-name CDS also depends on the reporting population. The CFTC and SEC holdout medians are USD 55m and USD 2m respectively.

The public data describe reported flows. The EUR experiment uses a separate synthetic book. [Archive filters and coverage](docs/market-study.md#public-sample) · [Matched swap terms](docs/market-study.md#matched-eur-swaps) · [Rebuild the evidence](docs/market-study.md#reproduction)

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

### How much does the hedge help?

![Pre-cap EAD for 40 combinations of hedge direction, margin period and signed cash collateral](docs/figures/benchmark-stresses.png)

Each row pairs two USD 10m swaps with the same combined USD 80,000 mark. At ten business days and USD 80,000 received, changing the two-year payer to a receiver reduces EAD from **USD 154,665 to USD 100,204**. Additional collateral still lowers potential future exposure (PFE) after replacement cost reaches zero. These are synthetic sensitivities with fixed marks.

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

## Portfolio stress study

On the 4,096-trade demonstration book, adding **10 business days** to effective MPOR raises EAD by **USD 99.38m**, and **halving received variation margin** raises it by **USD 34.01m**.

![Portfolio EAD changes from the independent MPOR and received VM stresses](docs/figures/margin-stresses.png)

Both stresses use the same trades, signed marks, FX rates and netting membership. Each changes one input relative to the base. Replacement cost (RC) and potential future exposure (PFE) are component totals before caps. Amounts are in USD millions.

| Recalculation | Pre-cap RC | Pre-cap PFE | Final EAD | Δ EAD | Δ EAD % |
|---|---:|---:|---:|---:|---:|
| Base | 122.39 | 1,109.01 | 1,721.21 | 0.00 | 0.00% |
| Add 10 business days to effective MPOR on margined sets | 122.39 | 1,181.41 | 1,820.59 | +99.38 | +5.77% |
| Halve received variation margin | 143.54 | 1,112.17 | 1,755.23 | +34.01 | +1.98% |

Longer margin period of risk (MPOR) raises pre-cap PFE by USD 72.39m through the maturity factor. The variation-margin stress increases pre-cap replacement cost by USD 21.14m and also affects the PFE multiplier. Final EAD changes reflect alpha and any binding caps. Deltas use unrounded results.

The **4,096 trades, 64 counterparties and 82 netting sets** form a simulated portfolio. Size and tenor summaries come from 20 public DTCC reports from 1–4 December 2026, and ECB reference rates supply FX as of 4 December. Trade memberships, marks and margin balances are simulated. [Construction, filters and coverage](docs/portfolio-data.md)

## Explore the results

| Entry point | Workflow |
|---|---|
| **Streamlit dashboard** | Run the published preset, build a custom demo or upload a portfolio. Adjust either stress, rank counterparty exposures and drill down to a netting set. |
| **Jupyter notebook** | Inspect the executed evidence on GitHub or run the same figures and tables locally with a different portfolio, shock, counterparty or netting set. |
| **CLI and Excel audit** | Generate the input files, reproduce the scenario table and export base or stressed exposures. Trace netting-set totals through add-ons, hedging sets and individual trade components. |

The notebook works through netting set **CP0023-A**. Its base EAD is **USD 15.38m** before caps and **USD 12.82m** after the unmargined EAD cap. The bridge shows the two alpha-scaled contributions and the **USD 2.56m** reduction. Both interfaces export the same workbook format, with base-input hashes and any applied shock recorded in the Run sheet. [Worked notebook](notebooks/sa_ccr_analysis.ipynb)

### Run locally

Python 3.10 or newer. From the repository root on macOS or Linux:

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[app,notebook]"
~~~

For the FX retest, open **Empirical validation** in Streamlit or section 11 of the notebook. The default run reads packaged evidence and recalculates all matched exposures offline.

~~~bash
python scripts/flow_study.py --audit scratch/validation.xlsx
python -m scripts.tests.test_flow_study -v
python -m streamlit run scripts/dashboard.py
~~~

[Rebuild the six-month study from public archives](docs/flow-validation.md#reproduction)

Select **Market study** in the dashboard or run section 10 of the notebook. The included snapshots work offline. The workbook contains archive counts, distribution comparisons, trade marks, netting sets and numerical checks.

~~~bash
python scripts/market_study.py --audit scratch/market.xlsx
python -m scripts.tests.test_market -v
python -m streamlit run scripts/dashboard.py
~~~

Run the 15 instrument cases and export their audit. Select **Instruments** in Streamlit or open section 9 of the notebook. The study script uses the base installation. The chart export requires the notebook extra.

~~~bash
python scripts/instrument_study.py --audit scratch/instruments.xlsx
python -m scripts.tests.test_instruments -v
python -m streamlit run scripts/dashboard.py
~~~

To edit the contracts, write a fresh portfolio directory and calculate it through the ordinary CLI. Unchanged inputs produce a control total of **USD 3,648,477.24** across the 15 standalone sets. This total adds alternative cases and has no investment interpretation.

~~~bash
saccr instruments --output-dir scratch/instruments
saccr calculate --portfolio scratch/instruments --output scratch/replay.xlsx
python scripts/instrument_study.py --figures docs/figures
~~~

### Reproduce the independent comparison

Run the offline comparison. It prints **46/49** matched cases, lists the three differences and writes the eight-sheet audit. In Streamlit, select **Validation**. The notebook reproduces the same comparison in section 8.

~~~bash
python scripts/compare_engines.py --audit scratch/benchmark.xlsx
python -m scripts.tests.test_benchmarks -v
python -m streamlit run scripts/dashboard.py
~~~

### Reproduce the agreement study

Reproduce the seven rows and export the shared-receipt audit. The second command prints **Portfolio EAD USD 176,118.62** and writes the workbook and a new input directory.

~~~bash
python scripts/agreement_sensitivity.py --figure docs/figures/agreements.png
saccr agreements --case received --output-dir scratch/shared --output scratch/shared.xlsx
saccr agreements --portfolio scratch/shared --output scratch/replay.xlsx
python -m scripts.tests.test_agreements -v
python -m scripts.tests.test_collateral -v
~~~

Select **Margin agreements** in the dashboard or use section 7 of the notebook. Both show trade coverage, collateral balances, group multipliers and the governing exposure. Choose **Portfolio stresses** for the larger simulated book.

Start Streamlit or open the notebook in JupyterLab. The app and notebook can also be installed independently with the corresponding extra.

~~~bash
python -m streamlit run scripts/dashboard.py
python -m jupyterlab notebooks/sa_ccr_analysis.ipynb
~~~

The notebook's parameter cell selects the portfolio directory and audit output path. Set a path ending in .xlsx to enable export. The [input contract](docs/input-format.md) lists the files used by all entry points.

### Reproduce the collateral study

Select **Collateral study** in the dashboard and choose one of the three inputs. The **Collateral comparison** tab shows matched results while **Netting sets** reconciles signed collateral and haircuts. In the notebook, set the first parameter cell's `COLLATERAL_CASE` to `cash`, `bond` or `fx-bond` for the same drill-down and workbook export.

~~~bash
python -m scripts.tests.test_collateral -v
python scripts/collateral_sensitivity.py --output-dir scratch/collateral-study \
  --figure docs/figures/collateral-comparison.png
saccr calculate --portfolio scratch/collateral-study/fx-bond \
  --output scratch/collateral-study/fx-bond-cli.xlsx
~~~

The study writes three input directories, three workbook audits and `comparison.csv`. Choose a new output directory for each run. The notebook extra supplies the PNG renderer for `--figure`.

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

## Model scope and validation

The engine implements bilateral Basel SA-CCR with single, split and shared margin agreements under CRE52.74–.76. It accepts signed cash balances or an inventory of eligible cash and sovereign bonds under the ratings-based haircut approach. The input supplies marks, FX rates, eligible collateral and legally recognised netting. [Conventions and scope](docs/methodology.md)

| Asset class | Supported products |
|---|---|
| Rates | Fixed and scheduled principal on vanilla and basis swaps, FRAs, European and Bermudan swaptions, caps and floors |
| FX | Deliverable forwards and European, American, Bermudan and Asian options with two leg amounts |
| Credit | Fixed and scheduled single-name and index CDS, European credit options, CDO tranches and nth-to-default |
| Equity | Forwards, swaps, index swaps, European, American, Bermudan and Asian options, single-name cash and asset digitals |
| Commodities | Forwards, swaps and European, American, Bermudan and Asian options across four hedging groups |

The engine reproduces all five [Basel CRE99 worked portfolios](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/99/inforce/2023-01-01/published/2020-03-27) within the precision of their published figures. The [validation notes](docs/validation.md) give the reference totals, sign checks and exposure cap cases. The next milestone expands the public-data calibration and tests it on held-out observations. [Roadmap](docs/roadmap.md)

| Directory | Contents |
|---|---|
| [saccr](saccr/) | Calculation engine, input format, scenario runner, reporting and market calibration |
| [scripts](scripts/) | Dashboard, calibration, numerical checks and study reproduction |
| [notebooks](notebooks/) | Executed exposure case study |
| [docs](docs/) | Methodology, data construction, validation and roadmap |
