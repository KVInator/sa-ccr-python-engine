# Reproducing the studies

Start with the [local installation](../README.md#run-locally). Run commands from the repository root. Figure commands writing to docs/figures replace the corresponding published images.

## Market, flow and instrument studies

For the FX retest, open **Empirical validation** in Streamlit or section 8 of the notebook. The default run reads packaged evidence and recalculates all matched exposures offline.

~~~bash
python scripts/flow_study.py --audit scratch/validation.xlsx
python -m scripts.tests.test_flow_study -v
~~~

[Rebuild the six-month study from public archives](flow-validation.md#reproduction)

Select **Market study** in the dashboard or run section 8 of the notebook. The included snapshots work offline. The workbook contains archive counts, distribution comparisons, trade marks, netting sets and numerical checks.

~~~bash
python scripts/market_study.py --audit scratch/market.xlsx
python -m scripts.tests.test_market -v
~~~

Run the 15 instrument cases and export their audit. Select **Instruments** in Streamlit or open section 5 of the notebook. The study script uses the base installation. The chart export requires the notebook extra.

~~~bash
python scripts/instrument_study.py --audit scratch/instruments.xlsx
python -m scripts.tests.test_instruments -v
~~~

To edit the contracts, write a fresh portfolio directory and calculate it through the ordinary CLI. Unchanged inputs produce a control total of **USD 3,648,477.24** across the 15 standalone sets. This total adds alternative cases and has no investment interpretation.

~~~bash
saccr instruments --output-dir scratch/instruments
saccr calculate --portfolio scratch/instruments --output scratch/replay.xlsx
python scripts/instrument_study.py --figures docs/figures
~~~

### Reproduce the independent comparison

Run the offline comparison. It prints **46/49** matched cases, lists the three differences and writes the eight-sheet audit. In Streamlit, select **Model Validation** and **Reference calculations**. The notebook reproduces the same comparison in section 8.

~~~bash
python scripts/compare_engines.py --audit scratch/benchmark.xlsx
python -m scripts.tests.test_benchmarks -v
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

Select **Margin agreements** in the dashboard or use section 4 of the notebook. Both show trade coverage, collateral balances, group multipliers and the governing exposure. Choose **Portfolio stresses** for the larger simulated book.

Open the notebook in JupyterLab. The app and notebook can also be installed independently with the corresponding extra.

~~~bash
python -m jupyterlab notebooks/sa_ccr_analysis.ipynb
~~~

The notebook's parameter cell selects the portfolio directory and audit output path. Set a path ending in .xlsx to enable export. The [input contract](input-format.md) lists the files used by all entry points.

### Reproduce the collateral study

Select **Portfolio stresses**, then **Collateral study** and choose one of the three inputs. The collateral comparison shows matched results while the netting-set drill-down reconciles signed collateral and haircuts. In the notebook, set the first parameter cell's `COLLATERAL_CASE` to `cash`, `bond` or `fx-bond` for the same drill-down and workbook export.

~~~bash
python -m scripts.tests.test_collateral -v
python scripts/collateral_sensitivity.py --output-dir scratch/collateral-study \
  --figure docs/figures/collateral-comparison.png
saccr calculate --portfolio scratch/collateral-study/fx-bond \
  --output scratch/collateral-study/fx-bond-cli.xlsx
~~~

The study writes three input directories, three workbook audits and `comparison.csv`. Choose a new output directory for each run. The notebook extra supplies the PNG renderer for `--figure`.

## Rebuild the published exhibits

From the repository root in the sa-ccr environment, use an unused scratch directory for demo and collateral files. The following commands reproduce all published charts and the associated comparison tables. Keep the workbooks under scratch. The simulation uses seed 150 with 32,768 paths. Select Exposure Dynamics and Monte Carlo exposure with the same settings to compare the six downloaded sheets.

~~~bash
python scripts/exhibits.py
saccr demo --output-dir scratch/figure-book
python scripts/portfolio_sensitivity.py --portfolio scratch/figure-book --figure scratch/exhibits/margin-stresses.png
python scripts/agreement_sensitivity.py --figure scratch/exhibits/agreements.png
python scripts/collateral_sensitivity.py --output-dir scratch/figure-collateral --figure scratch/exhibits/collateral-comparison.png
python scripts/instrument_study.py --figures scratch/exhibits --audit scratch/exhibits/instruments.xlsx
python scripts/market_study.py --figures scratch/exhibits --audit scratch/exhibits/market.xlsx
python scripts/flow_study.py --figures scratch/exhibits --audit scratch/exhibits/flows.xlsx
python scripts/compare_engines.py --figures scratch/exhibits --audit scratch/exhibits/benchmark.xlsx
python -m research.scaling
~~~

The last command prints individual timings, medians, peak process memory and repeated portfolio totals. Timings depend on machine load. The EAD comparisons use unrounded values. Rendered images can vary with installed fonts and renderer versions.
