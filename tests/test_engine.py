from dataclasses import replace
from datetime import date
from math import exp, sqrt

import pytest

from saccr import InputError, Portfolio, SaccrEngine
from saccr.domain import (
    Asset,
    FxSnapshot,
    Margin,
    NettingTerms,
    OptionPeriod,
    PremiumPayment,
    Trade,
)
from saccr.rules import maturity_factor, multiplier, supervisory_duration

FX = FxSnapshot(date(2026, 12, 4), "USD", {"USD": 1.0, "EUR": 1.25, "GBP": 1.5})
TERMS = NettingTerms("CP", "NS", True)


def run(*trades: Trade, terms: NettingTerms = TERMS, periods=(), payments=(), shifts=None):
    (result,) = SaccrEngine().calculate(
        Portfolio(FX, trades, (terms,), periods, payments, shifts or {})
    )
    return result


def ir(trade_id="IR", **kwargs):
    data = dict(
        product="irs",
        direction="pay_fixed",
        market_value=0,
        maturity_years=1,
        currency="USD",
        notional=1e6,
        start_years=0,
        end_years=1,
    )
    return Trade(trade_id, "CP", "NS", **(data | kwargs))


def fx(trade_id="FX", **kwargs):
    data = dict(
        product="fx_forward",
        direction="long_first",
        market_value=0,
        maturity_years=1,
        currency="EUR",
        notional=1e6,
        currency_2="USD",
        notional_2=1.25e6,
    )
    return Trade(trade_id, "CP", "NS", **(data | kwargs))


def equity(trade_id="EQ", **kwargs):
    data = dict(
        product="equity_swap",
        direction="long",
        market_value=0,
        maturity_years=1,
        currency="USD",
        reference="STOCK",
        quantity=10_000,
        unit_price=100.0,
    )
    return Trade(trade_id, "CP", "NS", **(data | kwargs))


def test_rates_sign_and_hedges_with_a_sold_payer_swaption():
    fixed_payer = ir(maturity_years=2, end_years=2)
    underlying = 0.05 * exp(-0.5 * 0.50**2)
    equivalent_notional = 2e6 * (1.0 - exp(-0.1)) / (exp(-0.05) - exp(-0.1))
    sold_payer = ir(
        "SWO",
        product="swaption",
        direction="sell",
        start_years=1,
        end_years=2,
        maturity_years=2,
        notional=equivalent_notional,
        settlement="physical",
        option_type="call",
        underlying=underlying,
        strike=0.05,
        expiry_years=1,
    )
    result = run(fixed_payer, sold_payer)
    assert result.ead == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize("asset,volatility", (("fx", 0.15), ("equity", 1.20), ("commodity", 0.70)))
def test_linear_and_option_hedges_share_the_same_subset(asset, volatility):
    price = 100 * exp(-0.5 * volatility**2)
    option = dict(
        direction="sell", option_type="call", underlying=price, strike=100, expiry_years=1
    )
    if asset == "fx":
        linear = fx()
        nonlinear = fx("FX2", product="fx_option", notional=2e6, notional_2=2.5e6, **option)
    else:
        fields = (
            {"commodity_group": "metals", "reference": "SILVER"} if asset == "commodity" else {}
        )
        linear = equity(product=f"{asset}_swap", **fields)
        nonlinear = equity("OPTION", product=f"{asset}_option", quantity=20_000, **fields, **option)
    result = run(linear, nonlinear)
    assert len(result.exposure.subsets) == 1
    assert result.ead == pytest.approx(0, abs=1e-9)


def test_protection_buyer_hedges_with_a_sold_spread_call():
    cds = ir(
        "CDS",
        product="cds",
        direction="buy_protection",
        reference="CORP",
        credit_grade="BBB",
        end_years=2,
        maturity_years=2,
    )
    sold_call = replace(
        cds,
        trade_id="CDS_CALL",
        product="cds_option",
        strike=0.03,
        underlying=0.03 * exp(-0.5),
        option_type="call",
        direction="sell",
        expiry_years=1,
        settlement="physical",
        start_years=1,
        notional=2e6 * (1 - exp(-0.1)) / (exp(-0.05) - exp(-0.1)),
    )
    result = run(cds, sold_call)
    assert len(result.exposure.subsets) == 1
    assert result.ead == pytest.approx(0, abs=1e-9)


def test_cross_fx_uses_larger_converted_leg_and_canonicalizes_pair():
    pay_gbp = fx(currency_2="GBP", notional_2=1e6)
    pay_eur = fx("FX2", currency="GBP", currency_2="EUR", notional=1e6, notional_2=1e6)
    result = run(pay_gbp, pay_eur)
    assert [row.effective_notional for row in result.exposure.trades] == [1.5e6, -1.5e6]
    assert result.ead == 0


def test_volatility_and_spot_exposure_stay_in_separate_hedging_sets():
    spot = equity()
    vol = equity("VOL", risk_factor="volatility", direction="short", unit_price=0.25, quantity=4e6)
    result = run(spot, vol)
    rows = {trade.risk.hedge.treatment: trade for trade in result.exposure.trades}
    assert rows["regular"].risk.factor == 0.32
    assert rows["volatility"].risk.factor == 1.60
    assert result.exposure.addon == pytest.approx(1.92e6)


def test_distinct_rate_bases_do_not_net_and_reversed_pairs_do():
    base = ir(product="basis_swap", direction="receive_first", basis_first="OIS", basis_second="3M")
    same = replace(base, trade_id="B2", basis_first="3M", basis_second="OIS")
    different = replace(base, trade_id="B3", basis_second="6M")
    result = run(base, same, different)
    assert len(result.exposure.hedges) == 2
    assert sum(row.addon == 0 for row in result.exposure.hedges) == 1


def test_short_rate_duration_and_maturity_have_independent_floors():
    result = run(ir(maturity_years=0.01, end_years=0.01))
    (row,) = result.exposure.trades
    assert supervisory_duration(0, 0.01) == 0.04
    assert maturity_factor(0.01, None) == 0.2
    assert row.effective_notional == 8000
    assert result.exposure.addon == 40


def test_mpor_disputes_weekly_margin_and_binding_counterfactual():
    terms = replace(
        TERMS,
        margin=Margin.TWO_WAY,
        remargin_days=5,
        hard_to_replace=True,
        qualifying_disputes=3,
        threshold=2e6,
        vm=250,
    )
    result = run(ir(), terms=terms)
    assert result.exposure.mpor_days == 40
    assert result.exposure.replacement_cost == 2e6
    assert result.unmargined.replacement_cost == 0
    assert result.unmargined.collateral == 250
    assert result.ead == result.unmargined.ead < result.exposure.ead
    assert result.binding_cap == "unmargined_ead"


def test_bank_only_variation_margin_stays_unmargined():
    result = run(ir(), terms=replace(TERMS, margin=Margin.BANK_POSTS, vm=-2_000, nica=1000))
    assert result.exposure.mpor_days is None
    assert result.exposure.replacement_cost == 1000
    assert result.unmargined is None


def test_reject_premium_exemption_on_margined_option():
    option = equity(
        product="equity_option",
        direction="sell",
        option_type="call",
        underlying=100,
        strike=105,
        expiry_years=1,
        premium_treatment="sold_option_zero",
        remaining_payment_obligation=False,
    )
    terms = replace(TERMS, margin=Margin.TWO_WAY)
    with pytest.raises(InputError, match="standalone unmargined"):
        run(option, terms=terms, payments=(PremiumPayment(option.trade_id, 10.0, True),))


def test_premium_ceiling_uses_only_unpaid_amounts():
    cds = ir(
        "CDS",
        product="cds",
        direction="sell_protection",
        reference="CORP",
        credit_grade="BBB",
        premium_treatment="protection_seller_cap",
    )
    result = run(
        cds,
        terms=replace(TERMS, enforceable_netting=False),
        payments=(
            PremiumPayment("CDS", 1000, True),
            PremiumPayment("CDS", 300, False),
        ),
    )
    assert result.premium_ceiling == result.ead == 300


@pytest.mark.parametrize("call", (True, False))
@pytest.mark.parametrize("bought", (True, False))
def test_cash_digital_sign_collar_and_binding_effective_notional_cap(call, bought):
    term = 1e-6
    digital = Trade(
        "D",
        "CP",
        "NS",
        "digital_cash_option",
        "buy" if bought else "sell",
        0,
        term,
        "USD",
        reference="EQ",
        option_type="call" if call else "put",
        cash_payout=100_000,
        underlying=100,
        strike=100,
        expiry_years=term,
    )
    terms = replace(TERMS, margin=Margin.TWO_WAY, estimated_mpor_days=40)
    (row,) = run(digital, terms=terms).exposure.trades
    sign = 1 if call == bought else -1
    assert row.digital.lower_strike == 95.0
    assert row.digital.upper_strike == 105.0
    assert row.digital.uncapped_effective_notional * sign > 312_500
    assert row.effective_notional == sign * 312_500


def test_cap_schedule_counts_parent_mark_once_and_preserves_payment_maturity():
    cap = Trade("CAP", "CP", "NS", "cap", "buy", 14_000, 0.76, "USD")
    schedule = (
        OptionPeriod("CAP", 0.25, 0.50, 0.51, 1e6, 0.04, 0.04),
        OptionPeriod("CAP", 0.50, 0.75, 0.76, 2e6, 0.041, 0.04),
    )
    result = run(cap, periods=schedule)
    assert result.exposure.market_value == result.exposure.replacement_cost == 14_000
    assert [r.maturity_factor for r in result.exposure.trades] == [sqrt(0.51), sqrt(0.76)]
    assert [r.expiry_years for r in result.exposure.trades] == [0.25, 0.50]


def test_nth_to_default_boundaries_are_derived():
    trade = ir(
        "NTD",
        product="nth_to_default",
        direction="buy_protection",
        credit_grade="BBB",
        reference="BASKET",
        default_order=3,
        basket_size=100,
    )
    (row,) = run(trade).exposure.trades
    assert (row.attachment, row.detachment) == (0.02, 0.03)
    assert row.supervisory_delta == pytest.approx(15 / (1.28 * 1.42))


def test_one_shift_per_currency_and_invalid_negative_rate_error():
    option = ir(
        "OPT",
        product="swaption",
        direction="buy",
        start_years=0.5,
        end_years=1,
        settlement="physical",
        option_type="put",
        underlying=-0.01,
        strike=0,
        expiry_years=0.5,
    )
    with pytest.raises(InputError, match="positive shifted"):
        run(option)
    result = run(option, shifts={"USD": 0.02})
    (row,) = result.exposure.trades
    assert row.rate_shift == 0.02 and -1 < row.supervisory_delta < 0


@pytest.mark.parametrize(
    "trades,terms,reason",
    (
        ((ir(), ir()), TERMS, "duplicate trade_id"),
        ((ir(), replace(ir("IR2"), counterparty_id="OTHER")), TERMS, "counterparty differs"),
        ((ir(), ir("IR2")), replace(TERMS, enforceable_netting=False), "exactly one trade"),
    ),
)
def test_reject_inconsistent_netting_memberships(trades, terms, reason):
    with pytest.raises(InputError, match=reason):
        run(*trades, terms=terms)


def test_order_invariance_and_no_inter_asset_offsets():
    positions = (ir(), fx(), equity())
    forward = run(*positions).exposure
    backward = run(*reversed(positions)).exposure
    assert forward == backward
    assert forward.addon == sum(value for _, value in forward.asset_addons)
    assert dict(forward.asset_addons)[Asset.FX] == 50_000


def test_multiplier_limits():
    assert multiplier(0, 5000) == multiplier(200, 100) == multiplier(-100, 0) == 1
    assert multiplier(-1e20, 5000) == 0.05
    assert multiplier(-800, 5000) < multiplier(-200, 5000) < 1


def test_commodity_reference_classification_cannot_change_by_trade():
    energy = equity(
        product="commodity_swap", commodity_group="energy", reference="POWER", electricity=True
    )
    metals = replace(energy, trade_id="BAD", electricity=False, commodity_group="metals")
    with pytest.raises(InputError, match="inconsistent classification"):
        run(energy, metals)


def test_large_margined_set_uses_twenty_day_floor_on_original_trade_count():
    terms = replace(TERMS, margin=Margin.TWO_WAY)
    trades = tuple(ir(f"IR{i}") for i in range(5001))
    assert run(*trades, terms=terms).exposure.mpor_days == 20
