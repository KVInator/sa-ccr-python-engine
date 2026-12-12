# SA-CCR Python Engine

How much does legal netting change exposure at default (EAD)? On two synthetic USD swaps with **USD 60,000 net cash received**, EAD is **USD 44,386.91** under one legal set and **USD 176,118.62** when two legal sets share one margin agreement. Both the loss of close-out offsets and the change in potential future exposure (PFE) matter.

![Scaled replacement cost and potential future exposure across seven arrangements](docs/figures/agreements.png)

[Run locally](#run-locally) · [Dashboard](scripts/dashboard.py) · [Executed notebook](notebooks/sa_ccr_analysis.ipynb) · [Methodology](docs/methodology.md) · [Validation](docs/validation.md)

## Legal sets and margin agreements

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

Reproduce the seven rows and export the shared-receipt audit. The second command prints **Portfolio EAD USD 176,118.62** and writes the workbook and a new input directory.

~~~bash
python scripts/agreement_sensitivity.py --figure docs/figures/agreements.png
saccr agreements --case received --output-dir scratch/shared --output scratch/shared.xlsx
saccr agreements --portfolio scratch/shared --output scratch/replay.xlsx
python scripts/validate_agreements.py -v
python scripts/validate_collateral.py -v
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
python scripts/validate_collateral.py -v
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
| Rates | Fixed-for-floating and single-currency basis swaps, FRAs, European swaptions, caps and floors |
| FX | Deliverable forwards and European options with two leg amounts |
| Credit | Single-name and index CDS and European options, CDO tranches and nth-to-default |
| Equity | Forwards, swaps, index swaps, European and cash-or-nothing single-name options |
| Commodities | Forwards, swaps and European options across four hedging groups |

The engine reproduces all five [Basel CRE99 worked portfolios](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/99/inforce/2023-01-01/published/2020-03-27) within the precision of their published figures. The [validation notes](docs/validation.md) give the reference totals, sign checks and exposure cap cases. The next milestone compares matched portfolios against a second implementation. [Roadmap](docs/roadmap.md)

| Directory | Contents |
|---|---|
| [saccr](saccr/) | Calculation engine, input format, scenario runner, reporting and market calibration |
| [scripts](scripts/) | Dashboard, calibration, numerical checks and study reproduction |
| [notebooks](notebooks/) | Executed exposure case study |
| [docs](docs/) | Methodology, data construction, validation and roadmap |
