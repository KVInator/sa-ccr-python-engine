# SA-CCR Python Engine

How much does exposure at default (EAD) change when derivatives take longer to close out or a counterparty posts less variation margin? On the same 4,096-trade demonstration book, adding **10 business days to effective MPOR** raises EAD by **USD 99.38m**, while **halving received variation margin** raises it by **USD 34.01m**.

![Horizontal comparison of the two independent stresses. The MPOR increase adds USD 99.38m to EAD and the reduction in received variation margin adds USD 34.01m.](docs/figures/margin-stresses.png)

[Dashboard](scripts/dashboard.py) · [Executed notebook](notebooks/sa_ccr_analysis.ipynb) · [Methodology](docs/methodology.md) · [Validation](docs/validation.md)

## Results at a glance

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

Start Streamlit or open the notebook in JupyterLab. The app and notebook can also be installed independently with the corresponding extra.

~~~bash
python -m streamlit run scripts/dashboard.py
python -m jupyterlab notebooks/sa_ccr_analysis.ipynb
~~~

The notebook's parameter cell selects the portfolio directory and audit output path. Set a path ending in .xlsx to enable export. The [input contract](docs/input-format.md) lists the files used by all entry points.

### Reproduce the case study

~~~bash
saccr demo --output-dir scratch/demo
python scripts/portfolio_sensitivity.py --portfolio scratch/demo
saccr calculate --portfolio scratch/demo --output scratch/demo-audit.xlsx
saccr calculate --portfolio scratch/demo --scenario mpor --mpor-days 10 --output scratch/mpor-audit.xlsx
~~~

The generator uses seed **20261204** by default. The demo and audits run offline after installation. The notebook extra includes the renderer used to regenerate the headline figure.

~~~bash
python scripts/portfolio_sensitivity.py --portfolio scratch/demo --figure docs/figures/margin-stresses.png
~~~

## Model scope and validation

The engine implements the Basel CRE52 bilateral cash-collateral calculation with **one margin arrangement per legal netting set**. It handles two-way and one-way cash margin, signed variation margin and net independent collateral, supervisory MPOR floors, and supported standalone premium treatments. The input supplies marks, FX rates, legally recognised netting and cash collateral.

| Asset class | Supported products |
|---|---|
| Rates | Fixed-for-floating and single-currency basis swaps, FRAs, European swaptions, caps and floors |
| FX | Deliverable forwards and European options with two leg amounts |
| Credit | Single-name and index CDS and European options, CDO tranches and nth-to-default |
| Equity | Forwards, swaps, index swaps, European and cash-or-nothing single-name options |
| Commodities | Forwards, swaps and European options across four hedging groups |

The engine reproduces all five [Basel CRE99 worked portfolios](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/99/inforce/2023-01-01/published/2020-03-27) within the precision of their published figures. The [validation notes](docs/validation.md) give the reference totals, sign checks and exposure cap cases. The next extension is an itemised collateral inventory with security and FX haircuts. [Roadmap](docs/roadmap.md)

| Directory | Contents |
|---|---|
| [saccr](saccr/) | Calculation engine, input format, scenario runner, reporting and market calibration |
| [scripts](scripts/) | Dashboard, public-data calibration and reproducible sensitivity figure |
| [notebooks](notebooks/) | Executed exposure case study |
| [docs](docs/) | Methodology, data construction, validation and roadmap |
