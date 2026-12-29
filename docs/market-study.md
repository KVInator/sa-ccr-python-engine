# Public transaction flows and matched swap valuations

Two experiments answer different questions. The first measures how closely a generator fitted on November reports follows subsequent transaction sizes. The second measures the effect of changing trade marks on a fixed, synthetic book. Public reports do not reveal the bank's holdings, legal agreements or collateral. The original four-day [demo](portfolio-data.md) remains available as a regression control.

## Public sample

The [archive manifest](../saccr/data/market.json) records the URL, SHA-256 digest, day and exclusion counts for 180 [DTCC](https://pddata.dtcc.com/) daily cumulative files. Each weekday supplies CFTC rates, FX, credit, commodities and equities, plus SEC credit. The 20 CFTC files shared with the demo have matching hashes. All conversions use the [ECB](https://data.ecb.europa.eu/data/datasets/EXR) 30 October 2026 snapshot in USD per currency unit. Holding conversion rates fixed removes changes in the translation convention.

| Sample | Fit, 2–27 Nov 2026 | Holdout, 30 Nov–11 Dec 2026 | Holdout median USD | Generated median USD |
|---|---:|---:|---:|---:|
| Rates swaps | 203,775 | 116,381 | 30,164,400 | 31,945,551 |
| FX forwards | 4,464 | 5,568 | 2,679,779 | 8,309,139 |
| CFTC single-name CDS | 221 | 135 | 55,000,000 | 80,257,145 |
| SEC single-name CDS | 4,366 | 2,872 | 2,000,000 | 2,178,895 |
| Index CDS | 31,206 | 12,774 | 24,578,400 | 23,331,859 |
| Equity swaps | 4,272,949 | 2,080,612 | 8,200 | 8,428 |
| Commodities | 54,599 | 24,746 | 220,000 | 260,007 |

The [filters](../research/calibrate_dtcc.py) use FISN prefixes for OIS and fixed-floating swaps, deliverable forward proxies and single-stock or index equity swaps. CFTC credit uses exact corporate single-name and index labels. SEC adds senior and subordinated corporate names. The commodity sample covers the entire commodity file. These are proxy groups with different reporting populations. No cross-repository deduplication or lifecycle reconstruction is attempted.

| First applicable exclusion | Messages |
|---|---:|
| Malformed CSV field count | 2 |
| Action and event other than the NEWT/TRAD combination | 15,009,500 |
| Outside proxy groups | 1,644,744 |
| Outside USD, EUR, GBP, JPY, CHF, CAD and AUD | 1,959,150 |
| Explicitly capped amount ending in + | 27,237 |
| Invalid or missing amount, expiry or FX pair | 3,845,227 |
| **Retained** | **6,814,668** |
| **Total** | **29,300,528** |

Capped observations remain in the exclusion ledger. Removing them can depress the upper tail. Missing currency falls in the currency filter. Even retained sizes may be rounded. Expiry must be after the report date and within 100 years on Actual/365. FX uses the non-USD leg or the larger translated leg for crosses. FX pairs are unordered. Other groups use leg one.

## Sampling and error measures

Only the 120 fit archives enter the sampler. Within each family, draw a currency and tenor band jointly with probability equal to the cell's frequency. Bands end at three months, one year, five years, ten years and 100 years, inclusive. Cells below 20 observations borrow both distributions from the same family and tenor. If that pool is also below 20, the entire family supplies both distributions, which can move the realised tenor outside its sampled band.

Interpolate remaining years linearly and USD amounts in log space between the 1st, 10th, 25th, 50th, 75th, 90th and 99th percentiles. Clamp both tails. Independent draws within a cell lose residual size and maturity dependence. The 4,096 draws per family give equal diagnostic weight to thin samples. They do not estimate product mix. The default seed is 20261211 with a separate stream per family.

A quantile gap equals generated divided by holdout, less one. Total variation is half the sum of absolute differences in category shares, including zero counts. A value of zero means identical shares. Orange marks absolute median gaps above 25% as a visual guide. This cutoff has no regulatory meaning.

For FX the fit median was USD 9.13m. The generated median fell to USD 8.31m while the holdout median fell to USD 2.68m. The shift between windows dominates the simulation error. Neither this sample nor one holdout identifies its cause. CFTC single-name results are especially uncertain given just 135 holdout reports.

## Matched EUR swaps

The [book](../saccr/analytics/marks.py) fixes 24 contracts valued on 11 December 2026, effective 18 December. Each set contains 1, 2, 3, 5, 7 and 10 year swaps. The four two-way agreements hold EUR 0, 50,000, 100,000 and 150,000 of cash VM. Thresholds are EUR 25,000, with zero minimum transfer and a 10-day MPOR.

[QuantLib](https://www.quantlib.org/) discounts and projects on one continuously compounded flat Actual/365 curve per scenario. Fixed coupons pay annually on Actual/365. A synthetic six-month EUR index resets with zero lag on Actual/360. All dates are unadjusted. The independent check values the floating leg as the difference between start and end discount factors and subtracts the discounted fixed coupons for a payer. Receiver signs reverse. Maximum allowed difference is EUR 0.00001 per valuation.

The adapter checks the contract digest, date, currency, exact trade identifiers, uniqueness and finite NPVs before replacing only marks. The engine recalculates each set. The 3% curve is the reference. At 4% all multipliers reach one. At 2% the aggregate mark is negative, yet individual sets still contribute positive RC. These synthetic shocks leave collateral frozen and exclude remargining or new trades.

## Reproduction

From the project root with the base package installed, the following commands need no network access.

~~~bash
python scripts/market_study.py --audit scratch/market.xlsx
python -m scripts.tests.test_market -v
~~~

To rebuild from source, use a fresh directory for the instrument export. The final data command downloads large daily archives and caches reduced arrays locally. Delete the reduced-v1 cache after editing extraction rules. Upstream revisions may change the hashes. Compare outputs before replacing any snapshots.

~~~bash
python -m pip install -e ".[research,notebook]"
mkdir -p scratch
python -m saccr instruments --output-dir scratch/reference-book
python -m research.reference_instruments scratch/reference-book scratch/reference.json
python scripts/instrument_study.py --reference scratch/reference.json
python -m research.price_swaps scratch/swap_marks.json
python -m research.market_sample --folder scratch/raw --output scratch/market.json
cmp scratch/market.json saccr/data/market.json
cmp scratch/swap_marks.json saccr/data/swap_marks.json
python scripts/market_study.py --figures scratch/figures
~~~

The captures used QuantLib 1.44, NumPy 2.5.5, PyArrow 26.0.1 and SciPy 1.18.1. Binary library and metadata changes may break exact file comparison. Inspect the archive hashes and numerical residuals separately.
