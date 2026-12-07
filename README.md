# SA-CCR Python Engine

Calculate Basel Standardised Approach for Counterparty Credit Risk (SA-CCR) exposure from a book of bilateral derivatives. Follow each trade from its signed effective notional through hedging-set aggregation, collateral treatment, and exposure at default (EAD).

The engine implements **Basel CRE52** for interest rates, FX, credit, equity and commodities, in the bilateral cash-collateral scope described below. Both the CLI and Streamlit call the same calculation. The Excel audit records original marks separately from decomposed exposure components and shows the full unmargined counterfactual for margined sets.

## What the example shows

The demonstration book has **4,096 simulated trades, 64 counterparties, and 82 netting sets**. It uses observed trade-size and remaining-tenor summaries from 20 DTCC public reports and ECB reference exchange rates as of **4 December 2026**. Portfolio membership, market values, and collateral agreements are simulated.

| Recalculation | Final EAD (USD millions) | Change from base |
|---|---:|---:|
| Base | 1,721.21 | |
| Add ten business days to effective MPOR on margined sets | 1,820.59 | +5.77% |
| Reduce received variation margin by half | 1,755.23 | +1.98% |

The MPOR experiment changes the maturity factor and PFE. The variation-margin experiment mainly changes replacement cost on this book. The results describe the demonstration only. [Data and experiment design](docs/portfolio-data.md)

## Run

Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev,app]"

saccr demo --output-dir scratch/demo
saccr calculate --portfolio scratch/demo --output scratch/demo-audit.xlsx
python scripts/portfolio_sensitivity.py --portfolio scratch/demo
python -m pytest
```

On Windows, activate with `.venv\Scripts\activate`. Launch the dashboard with `streamlit run app.py` to use the built-in demo or upload a portfolio. The CLI reads the same named files. [Input contract](docs/input-format.md)

## Model and validation

| Asset class | Implemented products |
|---|---|
| Rates | Fixed-for-floating and single-currency basis swaps, FRAs, European swaptions, caps and floors |
| FX | Deliverable forwards and European options with two leg amounts |
| Credit | Single-name and index CDS and European options, CDO tranches and nth-to-default |
| Equity | Forwards, swaps, index swaps, European and cash-or-nothing single-name options |
| Commodities | Forwards, swaps and European options in four hedging sets |

The engine supports two-way and one-way cash-margin agreements, signed NICA and VM, supervisory MPOR floors, spot and volatility/variance hedging sets for the supported equity and commodity products, and explicit standalone premium treatments. Portfolio input supplies trade marks, legally recognised netting sets and eligible cash collateral.

Validation covers all five published [Basel CRE99 worked portfolios](https://www.bis.org/committees/bcbs/basel-framework/standard/cre/99/inforce/2023-01-01/published/2020-03-27), signed trade-level exposures, and regression cases for option decomposition, netting and EAD caps. See the [worked reconciliation](docs/validation.md) and [CRE52 conventions](docs/methodology.md).

The current scope is bilateral EAD with one margin arrangement per netting set. [Extensions](docs/roadmap.md) covers non-cash collateral, shared and multiple CSAs, and a public implementation comparison.

## Code layout

| Location | Responsibility |
|---|---|
| `src/saccr/domain.py` | Trade economics, portfolio inputs and validation |
| `src/saccr/rules.py`, `engine.py` | Supervisory calculations, hedging sets, aggregation and EAD |
| `src/saccr/io.py`, `report.py` | Portfolio inputs and Excel audit |
| `src/saccr/demo.py`, `scripts/` | Public-data calibration, simulated portfolios and margin sensitivity |
| `app.py`, `tests/` | Streamlit interface and numerical verification |
