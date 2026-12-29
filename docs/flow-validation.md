# FX transaction size validation

**Decision as of 16 December 2026.** Retain the v1.2 conditional sampler for controlled research comparisons. Defer adoption of the platform model. Both produce material size errors on held-out observations. Neither has demonstrated that it can reconstruct a dealer portfolio from transaction reports.

[Executed analysis](../notebooks/sa_ccr_analysis.ipynb) · [Captured evidence](../saccr/data/flow_validation.json) · [Development code](../research/fit_flows.py) · [Exposure replay](../saccr/validation/flow_study.py)

## Findings and disposition

Severity reflects impact on the stated research use. It is a judgement for this experiment with no regulatory threshold.

| Finding | Severity | Evidence | Action and residual risk |
|---|---|---|---|
| FX size distribution shifts | High | Conditional median USD 8.31m versus USD 2.68m in the replay | Keep the observed and simulated distributions visible. The cause of the reporting mix change remains unresolved. |
| Platform weighting fails its retest | High | The selected challenger missed synthetic EAD by −30.8% versus −19.9% for Conditional | Keep the challenger separate. Require further non-overlapping retests across reporting regimes before reconsideration. |
| Tail miss under a single lognormal fit | High | Replay EAD exceeded the size reference by 943.5% | Reject this fit for the exposure experiment. Inspect the upper quantiles even when medians appear close. |
| Thin credit samples | Moderate | Four weekdays have zero CFTC single-name observations after filtering | Keep counts beside drift measures and separate SEC results. Sampling variation can mimic instability. |
| Truncation and missing data | Moderate | Extreme assignments to flagged FX sizes leave disjoint median ranges | Preserve the exclusion ledger. These bounds say little about the unobserved upper tail. |

## Data and controls

The [DTCC public reports](https://pddata.dtcc.com/) cover every weekday from 15 June through 15 December 2026. Each day contributes three archives. The audit records file names, SHA-256 digests, row counts and first applicable exclusions. The [loader](../research/flow_history.py) checks all 90 overlapping archive hashes against v1.2. The [archive URL pattern](../research/market_sample.py) and [classification rules](market-study.md#public-sample) are shared across versions.

| Feed | Messages | Retained | Family detail |
|---|---:|---:|---|
| CFTC FX | 8,118,299 | 38,658 | Forward proxies |
| CFTC credit | 255,483 | 172,021 | 170,447 index and 1,574 single-name CDS |
| SEC credit | 278,076 | 35,520 | Single-name CDS |
| **Total** | **8,651,858** | **246,199** | **396 archives across 132 weekdays** |

CFTC single-name medians are undefined on 3 July, 7 September, 12 October and 26 November. The daily ledger gives zero counts on those dates. The six-month study focuses on FX and credit. The earlier seven-sample experiment remains unchanged. Its six-week observations overlap this panel and must not be counted twice.

All sizes use the fixed 30 October ECB conversion table from v1.2. This supplies common USD units and preserves the original replay. For earlier windows, the table uses later exchange rates. Interpret them as retrospective constant-currency comparisons. A point-in-time forecasting exercise would require contemporaneous conversion histories. Platform identifiers are labels in the reports. They cannot establish changes in trading behaviour, reporting policy or individual firms.

## Diagnosing the original miss

Fit on 2–27 November and compare with 30 November–11 December. The retained FX median fell 70.7%. A percentile interval from 500 independent resamples of reporting days within each window spans **−84.2% to −63.3%**. Whole days retain within-day clustering. With only ten holdout days, serial dependence and holiday effects can limit coverage.

For group g, give each fit trade weight equal to its holdout group count divided by its fit group count. Use the first sorted size reaching half of the covered weight. Repeat after removing groups with fewer than 20 fit records.

| Fit amounts under different weights | Median USD | Holdout reports covered |
|---|---:|---:|
| Original fit | 9,132,042 | n/a |
| Currency pair | 9,057,041 | 5,561 / 5,568 |
| Currency pair, minimum 20 | 9,132,042 | 5,494 / 5,568 |
| Platform | 4,019,669 | 5,557 / 5,568 |
| Platform, minimum 20 | 4,993,384 | 4,954 / 5,568 |
| Observed holdout | 2,679,779 | 5,568 / 5,568 |

Platform composition accounts for more of the shift in this diagnostic. BILT rose from 31.8% to 47.4% of retained reports while its median stayed near USD 2m. TPSE fell from 30.6% to 10.7% with both medians above USD 13m. XOFF rose from 0.8% to 10.4% and its own median fell from USD 5.01m to USD 0.28m. The counterfactuals use later group shares, overlap one another and cannot be added or interpreted causally.

The fit excluded 150 capped and 57 invalid or missing FX observations. The holdout excluded 210 and 36. Assign all these rows zero or arbitrarily large amounts to bound the median. The resulting ranges are USD 8.43–9.83m and USD 2.05–3.08m. This stress admits even records with invalid expiry or pair. It excludes other currencies and products outside the proxy filter.

## Selection and retest design

Twenty folds use the preceding 20 weekdays to predict each subsequent five-day window from 13 July through 27 November. Training histories overlap. Holdouts do not. Each period uses 4,096 simulated sizes per model and seed 20261211. The analysis targets one-dimensional size marginals. Only Conditional also produces currency and tenor draws.

| Model | Training rule | Mean log W₁ | Weekly wins over Conditional |
|---|---|---:|---:|
| Conditional | [v1.2 cell and quantile rules](market-study.md#sampling-and-error-measures) refitted each fold | 0.3165 | Reference |
| Empirical | Sample observed sizes over 20 days with replacement | 0.2817 | 13 |
| Recent | Sample sizes from the latest five days | 0.3088 | 11 |
| Platform | Sample 20-day observations with latest five-day platform weights | **0.2693** | 12 |
| Lognormal | Fit the mean and population standard deviation of log USD sizes | 0.7112 | 0 |

Rank candidates by equally weighted mean first Wasserstein distance between natural-log sizes. This integrates absolute log-quantile gaps. The KS statistic is the largest absolute CDF difference. PSI sums the difference in bin shares times their log ratio, using unique training deciles, lower-bin assignment at equality and a half-count per bin before normalisation. Report distances descriptively. The dashboard draws binned cumulative shares for readability and computes distances on unbinned samples.

![Weekly KS distances across four samples](figures/drift.png)

The platform hypothesis arose from inspecting the original miss. The replay therefore measures diagnostic performance. It uses the frozen original Conditional fit and exactly reproduces the USD 8,309,139 generated median. For the fresh retest, refit each method on 16 November–11 December, then score 1,091 FX observations on 14–15 December. The selection routine reads only development scores. The two fresh days are too short for a general performance conclusion. Recent scored best on these two days alone. Selecting it after seeing those outcomes would consume the retest.

## Transmission to exposure

Map each set of sizes to the same 100 synthetic one-year EUR/USD forwards. Rank i from 0 to 99 uses percentile (i + 0.5)% and set i modulo 10. Ranks 10–19, 40–49 and 70–79 are short EUR. The remainder are long. Each USD size is paired with its equivalent in EUR at 1.1172 USD per EUR. All marks and collateral are zero, with enforceable netting and no margin. For each set the independent check multiplies the absolute signed USD sum by 4% and 1.4.

| Window | Size reference EAD | Conditional EAD | Platform EAD | Conditional log W₁ | Platform log W₁ |
|---|---:|---:|---:|---:|---:|
| Replay | $59.22m | $68.81m | $60.78m | 0.8063 | 0.7074 |
| Retest | $86.04m | $68.95m | $59.52m | 0.4190 | 0.5006 |

The reference applies observed size quantiles to the same artificial holdings. These are conditional exposure sensitivities. They cannot establish actual counterparty EAD, and changing the rank-to-direction mapping may change both magnitude and ordering. Platform improved replay EAD even though its median gap grew to +240.8%. The retest reversed the EAD ranking. Tail sizes and offsets matter independently of median accuracy.

## Reproduction

Run from the repository root after installing the package. The first two commands use packaged evidence. The research extra enables three additional statistical kernel tests and the raw rebuild. The notebook extra supplies the image renderer.

~~~bash
python scripts/flow_study.py --audit scratch/validation.xlsx
python -m scripts.tests.test_flow_study -v
python -m pip install -e ".[research,notebook]"
python -m scripts.tests.test_flow_study -v
python -m research.fit_flows --folder scratch/raw --output scratch/flow_validation.json
cmp scratch/flow_validation.json saccr/data/flow_validation.json
python scripts/flow_study.py --figures scratch/figures
~~~

The rebuild downloads all 396 ZIP files when absent. Use a new folder to force fresh downloads or after changing the filters. The capture used Python 3.12, NumPy 2.5.5, pandas 2.3.3, SciPy 1.18.1 and PyArrow 26.0.1. If a comparison differs, inspect archive hashes and library versions before comparing numerical results. The workbook includes the daily ledger, temporal splits, distributions, model scores, quantile inputs and exposure by set.
