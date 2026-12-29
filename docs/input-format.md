# Portfolio input contract

The optional schema_version in portfolio.json accepts the string "1.0". Omission selects the same schema and preserves legacy input hashes. Other versions fail at load time. Excel exports identify their format in the workbook Subject property as "SA-CCR audit schema 1.0".

A portfolio is a directory of UTF-8 files. CSV rows use a header, a decimal point, and `true` or `false` for booleans. The generator writes the complete column headers for supported inputs.

| File | Purpose |
|---|---|
| `portfolio.json` | `as_of` in ISO date format, `reporting_currency`, and optional `rate_shifts` mapping currency to decimal rate shift |
| `fx_rates.csv` | `currency`, `reporting_per_unit`. Include the reporting currency at exactly one. |
| `trades.csv` | One row per derivative contract |
| `netting_sets.csv` | One row per legal netting set |
| `collateral.csv` | Optional eligible cash and sovereign-bond positions by netting set |
| `notional_periods.csv` | Required for scheduled rate and credit principal |
| `exercise_dates.csv` | Required for Bermudan options |
| `option_periods.csv` | Required for cap or floor trades |
| `premium_payments.csv` | Required for a standalone premium treatment |

## Trades

The required columns are `trade_id`, `counterparty_id`, `netting_set_id`, `product`, `direction`, `market_value`, `maturity_years`, and `currency`. The identifiers are unique as applicable and the counterparty must match the set's terms. Currency codes use three uppercase letters. Market value is signed from the bank's perspective and already in reporting currency.

| Product inputs | Fields and convention |
|---|---|
| Rates and credit | `notional` in trade currency, `start_years` ($S$), `end_years` ($E$), `maturity_years` ($M$). Time values are non-negative year fractions from the valuation date. Linear trade maturity is $E$, with FRA settlement permitted at $S$ or $E$. For cap/floor notionals and dates come from the schedule. |
| FX | `notional` is in `currency` and `notional_2` is in `currency_2`. A forward uses `long_first` or `short_first`. |
| Basis rates | `basis_first` and `basis_second` identify the two indices in quote order. Use `receive_first` or `pay_first`. |
| Equity and commodity | `quantity`, `unit_price` in trade currency, and `reference`. Set `risk_factor` to `volatility` or `variance` when the contract references that factor. Commodities also require `commodity_group` of `energy`, `metals`, `agriculture`, or `other`. Use `electricity=true` for electricity. |
| Credit | `reference` and `credit_grade`. Use `AAA` through `CCC` in the Basel rating buckets for single names and `IG` or `SG` for indices. Linear CDS uses `buy_protection` or `sell_protection`. |
| European options | `option_type` of `call` or `put`, `direction` of `buy` or `sell`, `underlying`, `strike`, and `expiry_years` ($T$). Rates and credit options require `settlement` of `cash` ($M=T$) or `physical` ($M=E$), with $T=S$. FX, equity, and commodity use $M=T$. Supply the applicable forward input for supervisory delta where appropriate. |
| Cash digital | `digital_cash_option` uses the equity option convention with `cash_payout` in trade currency. |
| Tranche and default basket | `cdo_tranche` requires `attachment` and `detachment` as fractions and uses an index-style reference. `nth_to_default` takes integer `default_order` and `basket_size` and uses the supplied credit risk grade. Use protection-buyer or protection-seller direction. |
| Standalone premium treatment | Select `premium_treatment` of `sold_option_zero` or `protection_seller_cap` and include a payment schedule. A sold-option election requires `remaining_payment_obligation=false` and every premium paid upfront. |

Exact product and direction codes are defined by `PRODUCTS` in [domain.py](../saccr/core/domain.py). Rates use `pay_fixed` or `receive_fixed` for IRS and FRA. Linear equity and commodities use `long` or `short`.

## Scheduled principal and exercise

Generate a working example with `saccr instruments --output-dir scratch/instruments`. The regular portfolio and explicit agreement workflows both accept these inputs.

| Input | Contract |
|---|---|
| `notional_periods.csv` | Supply `trade_id,start_years,end_years,notional` for `irs`, `basis_swap`, `cds` or `cds_index` with blank parent notional. Intervals must exactly cover the parent start through end without gaps or overlap. Use positive local-currency amounts. A fixed parent notional excludes a schedule. |
| `exercise_dates.csv` | Supply `trade_id,exercise_years` for every remaining Bermudan opportunity, at least two distinct non-negative times. Latest must equal `expiry_years`. For a swaption the earliest must equal `start_years` and expiry must precede `end_years`. Use a European contract for a single remaining exercise. |
| `exercise_style` in `trades.csv` | Blank keeps the original product behaviour. Vanilla options accept `european`. Swaptions also accept `bermudan`. Spot-risk `fx_option`, `equity_option`, `equity_index_option` and `commodity_option` additionally accept `american`, `bermudan` and `asian`. Supply final permitted expiry as $T$. For Asian options use the current contractual average for `underlying` and the ordinary spot or leg inputs for notional. |
| `digital_asset_option` | Single-name equity, cash-equivalent settlement at expiry. Supply `quantity` in shares, `reference`, equal positive `unit_price` and `underlying`, positive `strike`, `option_type`, `expiry_years`, and `maturity_years` equal to expiry. Leave `cash_payout` and `exercise_style` blank. Use `buy` or `sell`. |

Use remaining year fractions from the same valuation date throughout. A date at zero represents today. The Notional Schedule sheet repeats the full average beside each period. Sum the weighted contributions only. Exercise Dates lists the contractual opportunities. [Calculation conventions](methodology.md#contract-schedules-and-exercise)

## Netting sets and schedules

Required set fields are `counterparty_id`, `netting_set_id`, and `enforceable_netting`. A set with `enforceable_netting=false` contains one trade. The default `margin` is `none`. Supported alternatives are `two_way`, `counterparty_posts` and `bank_posts`. Use signed `vm` and `nica` in reporting currency. Report counterparty `threshold` and `minimum_transfer` on sets with counterparty VM. Enter `estimated_mpor_days` and `remargin_days` in business days. The flag `hard_to_replace` and count `qualifying_disputes` reflect the CRE52 eligibility criteria as assessed outside the engine.

Each option period supplies `trade_id`, `start_years`, `end_years`, `maturity_years`, `notional`, `underlying`, and `strike`. Periods can have different contractual notionals and non-overlapping accrual intervals. The latest payment date matches the parent maturity. The parent carries the book mark.

Each premium row supplies `trade_id`, a positive `amount` in reporting currency, and `paid`. For zero-EAD sold options, the input election represents an upfront-paid premium outside a netting or margin agreement.

## Collateral inventory

Provide `exposure_currency` in `netting_sets.csv` for each inventory-backed set. Use the currency of its close-out exposure; `reporting_currency` only determines the unit of the results. Set scalar `vm` and `nica` to zero on that set. Other sets can use the original scalar inputs in reporting currency. Each collateral currency must have a rate in `fx_rates.csv`.

| Column | Input |
|---|---|
| `collateral_id`, `netting_set_id` | Unique position identifier and an existing netting set |
| `currency` | Currency of the position's gross market value |
| `direction` | `received` or `posted`, from the bank's perspective |
| `purpose` | `vm` or `independent` |
| `market_value` | Nonnegative as-of value in collateral currency before haircut or FX conversion |
| `segregated` | Optional boolean, default `false`. For independent collateral, indicates bankruptcy-remote segregation. |
| `kind` | `cash` by default or `sovereign_bond` |
| `issuer`, `rating`, `residual_maturity_years` | Required for a bond. Supply an eligible sovereign issuer, rating from `AAA` through `BB-`, and positive residual maturity. Leave blank for cash. |

Only supply positions whose eligibility has been established. Gross market value is supplied directly, allowing the valuation source to account for settlement and price conventions. VM rows must have a direction permitted by the agreement. The received-VM stress scales received VM positions while keeping posted VM and independent collateral fixed.

~~~csv
collateral_id,netting_set_id,currency,direction,purpose,market_value,segregated,kind,issuer,rating,residual_maturity_years
VM-1,NS-1,EUR,received,vm,800000,false,sovereign_bond,Synthetic sovereign,AAA,2
~~~

[Reproduce the matched fixtures](../README.md#reproduce-the-collateral-study)

## Explicit agreement books

Generate a complete example with `saccr agreements --case split --output-dir scratch/split --output scratch/split.xlsx`. The same files work in the dashboard's **Margin agreements** upload, the notebook's `AGREEMENT_DIR` and `saccr agreements --portfolio scratch/split --output scratch/replay.xlsx`.

| File | Ownership and constraints |
|---|---|
| `netting_sets.csv` | Legal close-out sets. Supply `counterparty_id`, `netting_set_id` and `enforceable_netting`. Leave all margin fields at defaults. Trades retain their legal set IDs. |
| `agreements.csv` | The terms schema above with `agreement_id` replacing `netting_set_id`. Each used VM agreement requires `enforceable_netting=true` and two-way or counterparty-posting margin. The legal set separately determines close-out eligibility. |
| `memberships.csv` | Exactly one row per original trade. Both `trade_id` and `agreement_id` columns are required. An empty agreement cell explicitly identifies an uncovered trade. |
| `agreement_collateral.csv` | Optional inventory using `agreement_id` in place of `netting_set_id`. The same agreement cannot also carry non-zero scalar VM or NICA. Omit `collateral.csv`. |

The valuation, FX, trade and option-period inputs are unchanged. An agreement can span multiple complete legal sets of one counterparty. Partial overlap between a shared agreement and other coverage is rejected. The ordinary `calculate` workflow remains available for standalone premium elections, bank-only posting terms and portfolio stress runs. The explicit agreement workflow calculates the supplied snapshot.

The Python adapter uses the existing validated `NettingTerms` and `CollateralPosition` records for agreement rows. Their internal ownership key holds the agreement ID in this mode. External files and the audit label it `agreement_id` or `agreement`. Source hashes cover the original input bytes. Re-exporting inputs normalises optional fields and CSV formatting.
