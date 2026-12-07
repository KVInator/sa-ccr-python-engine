# Public calibration and demonstration data

The source data describe **publicly disseminated transaction messages**, while the demonstration describes a **simulated as-of portfolio**. Public trades provide distributions of size and remaining tenor. Portfolios, legal identifiers, pricing inputs, marks, margin balances, and payment schedules are generated separately.

## Observations

The calibration uses the [DTCC CFTC Public Price Dissemination dashboard](https://pddata.dtcc.com/ppd/cftcdashboard) end-of-day cumulative CSVs for Rates, Forex, Credits, Equities, and Commodities on **1–4 December 2026**. The [ECB EXR dataset](https://data.ecb.europa.eu/data/datasets/exr/data-information) provides the 4 December daily reference rates for EUR against USD, GBP, JPY, CAD, CHF, and AUD. Each USD-per-currency rate is computed by dividing USD per EUR by the corresponding currency per EUR.

The input archives contained **3,648,252 messages**. Filters retain `NEWT` and `TRAD` rows in the proxy families below, with a supported currency, an uncapped positive reported amount and an expiry after the reference date. FX requires valid amounts and currencies on both legs. The parser drops amounts flagged with a trailing plus. It uses the applicable foreign leg, or the larger converted leg for a cross. Remaining tenor uses calendar days from 4 December divided by 365.

| Proxy family | Retained messages | Filter within asset class |
|---|---:|---|
| Rates | 48,811 | Fixed/floating and OIS swap FISNs |
| FX | 1,566 | Forward FISNs excluding NDFs |
| Credit index | 5,052 | Corporate index CDS FISN |
| Credit single name | 37 | Corporate single-name CDS FISN |
| Equity | 818,956 | Single-stock and index swap FISNs |
| Commodity | 9,907 | Commodity records with usable terms |
| **Total** | **884,329** | |

The observations are messages that satisfy these conditions. Corrections and cancellations are not applied to reconstruct positions. Capped sizes, missing fields and the currency filter can affect the distribution. The 37 single-name credit observations give a weak proxy for that family, and the chosen four days do not establish a market-wide distribution.

## Reproduce the calibration

The checked-in [calibration](../src/saccr/data/dtcc_ecb_2026-12-04.json) names each archive, records its checksum and filter counts, and includes the exact ECB API query. Obtain the listed cumulative reports from the DTCC dashboard and the ECB CSV from the query, then run:

```bash
python scripts/calibrate_dtcc.py \
  --reports scratch/raw/dtcc \
  --ecb scratch/raw/ecb.csv \
  --as-of 2026-12-04 \
  --output scratch/recalibrated.json
```

Only aggregate counts and quantiles are tracked. Demo and validation runs work offline after the package is installed.

## Generate and stress a book

The generator draws a tenor band using observed family counts. Within each band it samples notionals and tenors independently between adjacent empirical percentiles (10th, 25th, 50th, 75th, 90th). Product types and portfolio mix are chosen independently of message prevalence. The sample contains rates, FX, equity, credit and commodities. It includes deliverable cross-currency FX pairs, multiple rate bases, credit indices, volatility positions, option schedules and premium elections. Contract fields and marks are simulated using scale from the calibration. Actual transaction prices, legal terms and marks are outside the input.

The default seed is **20261204** on Python's `random.Random`. With the checked-in calibration and generator, 64 counterparties times 64 trades yields 4,096 original trades and 82 netting sets. The Excel audit records the generated input files by SHA-256.

The sensitivity script reruns the same book with identical marks, trades and netting membership. It applies two independent changes to the base:

1. Raise estimated MPOR to ten business days above each margined set's original effective MPOR and keep supervisory floors in force.
2. Halve positive VM in each set. Keep posted VM, NICA and agreement terms fixed.

The first example adds about **USD 99.38m** to final EAD through PFE. The second adds about **USD 34.01m** through RC and the multiplier. These are conditional stresses on simulated holdings.
