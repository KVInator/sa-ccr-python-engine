# Historical market replay

How much of a change in exposure survives the next variation margin call? Five separate 75-calendar-day windows reuse the [valuation fixtures](valuation.md) with the two-day FX runoff and new oil call excluded. Keep the FX forward in A1. All 13 contracts survive each window, which ends before the first quarterly premium. The four legal sets and two synthetic counterparties remain fixed. Actual days divided by 365 control the roll.

## Data and proxies

The [rebuild script](../research/history.py) retrieves CSV observations from the Federal Reserve Bank of St. Louis FRED service. Files stay under scratch. Use the original providers' terms for any further use. The packaged evidence contains calculated exposures, cash records, attribution and hashes. It excludes the source series.

| FRED series | Mapping into the synthetic USD book |
|---|---|
| [DGS1](https://fred.stlouisfed.org/series/DGS1), [DGS2](https://fred.stlouisfed.org/series/DGS2) | Treasury constant maturity yield changes in percentage points divided by 100. Move the 3.5% base rate by the one-year change and tilt the curve by the change in the two-year minus one-year slope. |
| [DEXUSEU](https://fred.stlouisfed.org/series/DEXUSEU) | USD per EUR, scaled to open at 1.10 |
| [SP500](https://fred.stlouisfed.org/series/SP500) | S&P 500 price index relative to opening level, scaled to 100 for the stock proxy |
| [DCOILWTICO](https://fred.stlouisfed.org/series/DCOILWTICO) | WTI spot relative to opening level, scaled to USD 70 |
| [VIXCLS](https://fred.stlouisfed.org/series/VIXCLS) | Cboe VIX divided by 100 as a shared option volatility proxy. Normal rate volatility equals 5% of that decimal value. |
| [BAA10Y](https://fred.stlouisfed.org/series/BAA10Y) | Moody’s Baa yield less ten-year Treasury yield divided by 100 as a spread proxy for both credit names. |

The level of VIX and the credit spread enter on each date. The other proxies use changes from the window opening. Opening EAD happens to coincide across these windows because the same supervisory terms apply and the opening calls leave RC at its floor. Opening marks and cash differ.

Retain only weekdays with all seven observations. Skip blanks and missing dates without carrying values forward. The calendar is an intersection of reporting dates and can omit actual call days. Retain calendar time across gaps. Require 45 observations and coverage near both boundaries. Nonpositive spot, volatility or credit levels invalidate the window. The 2020 sample ends on 17 April. Negative oil prices are outside this model. FRED data can be revised and observation times differ. These are retrospective scenarios with proxy curves and volatilities, unsuitable for point-in-time trading inference or historical bank exposure claims.

## Cash and attribution

Begin each window with zero cash and settle an opening call. For each set, target signed VM is the sign of its mark times the excess absolute mark over USD 50,000, floored at zero. Transfer only differences of at least USD 25,000. Calls settle immediately on shared dates. Keep daily remargining and ten-day MPOR fixed throughout.

Frozen EAD holds the first settled cash throughout. Before-call EAD uses the previous settled balance, initially zero. After-call EAD uses the current settled balance. The closing margin effect compares after-call with frozen. It includes the entire path of cash adjustments. It is distinct from the final day's call.

Roll the opening markets to closing maturities at frozen cash. Replace market parameters in all 128 combinations and average incremental effects across orders using the same seven-factor Shapley calculation as the controlled experiment. Opening plus roll plus joint market move plus cash effect equals closing EAD. The sign of the cash effect can reverse when opening collateral would have become excessive under later marks.

## Reproduction

From the installed checkout, the first command exports the packaged results offline. The next two download the full series and calculate a fresh audit. Omit the download flag to reuse local CSV files.

~~~bash
python scripts/history.py --audit scratch/history.xlsx
python -m research.history --download
python scripts/history.py --history scratch/fred/history.json --audit scratch/rebuilt.xlsx
~~~

Compare the Windows sheet hashes before comparing results. Each SHA-256 covers ordered common dates and their seven numeric observations in SERIES order, serialised by the window function. Changes can indicate provider revisions or a different calendar. The app and notebook default to the released snapshot. Each audit includes Run, Windows, Daily, Calls and Effects. USD values retain full calculation precision.

These five selected periods provide stress comparisons. Their small size and non-contiguous dates limit statistical interpretation. They do not estimate long-run exposure probabilities or calibrate a joint risk-factor model.
