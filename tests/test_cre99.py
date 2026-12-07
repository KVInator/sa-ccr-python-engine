"""Inputs and displayed reference results from BIS CRE99.20–99.97."""

from dataclasses import replace
from datetime import date

import pytest

from saccr import Portfolio, SaccrEngine
from saccr.domain import Asset, FxSnapshot, Margin, NettingTerms, Trade


def case(case_number: int) -> Portfolio:
    # CRE99 publishes notionals and MTM in USD thousands. EUR labels here
    # designate the hedging currency, with an explicit conversion on input.
    fx = FxSnapshot(date(2023, 1, 1), "USD", {"USD": 1.0, "EUR": 1.25})
    cp, netting_set = "CRE99", f"EX{case_number}"

    def rates(trade_id, direction, amount, maturity, mtm):
        return Trade(
            trade_id,
            cp,
            netting_set,
            "irs",
            direction,
            mtm,
            maturity,
            "USD",
            notional=amount,
            start_years=0,
            end_years=maturity,
        )

    swaption = Trade(
        "IR3",
        cp,
        netting_set,
        "swaption",
        "buy",
        50_000,
        11,
        "EUR",
        notional=5e6 / fx.rates["EUR"],
        start_years=1,
        end_years=11,
        settlement="physical",
        option_type="put",
        underlying=0.06,
        strike=0.05,
        expiry_years=1,
    )
    ir_trades = (
        rates("IR1", "pay_fixed", 10e6, 10, 30_000),
        rates("IR2", "receive_fixed", 10e6, 4, -20_000),
        swaption,
    )

    def credit(trade_id, name, rating, direction, currency, maturity, mtm):
        product = "cds_index" if rating == "IG" else "cds"
        return Trade(
            trade_id,
            cp,
            netting_set,
            product,
            direction,
            mtm,
            maturity,
            currency,
            notional=10e6 / fx.rates[currency],
            start_years=0,
            end_years=maturity,
            reference=name,
            credit_grade=rating,
        )

    credit_trades = (
        credit("CR1", "FIRM_A", "AA", "buy_protection", "USD", 3, 20_000),
        credit("CR2", "FIRM_B", "BBB", "sell_protection", "EUR", 6, -40_000),
        credit("CR3", "CDX_IG", "IG", "buy_protection", "USD", 5, 0),
    )

    def commodity(trade_id, name, group, direction, maturity, usd_size, mtm):
        return Trade(
            trade_id,
            cp,
            netting_set,
            "commodity_forward",
            direction,
            mtm,
            maturity,
            "USD",
            reference=name,
            commodity_group=group,
            quantity=usd_size / 100,
            unit_price=100,
        )

    commodity_trades = (
        commodity("CO1", "CRUDE_OIL", "energy", "long", 0.75, 10e6, -50_000),
        commodity("CO2", "CRUDE_OIL", "energy", "short", 2, 20e6, -30_000),
        commodity("CO3", "SILVER", "metals", "long", 5, 10e6, 100_000),
    )
    trades = {
        1: ir_trades,
        2: credit_trades,
        3: commodity_trades,
        4: ir_trades + credit_trades,
        5: ir_trades + commodity_trades,
    }[case_number]
    terms = NettingTerms(cp, netting_set, True)
    if case_number == 5:
        terms = replace(
            terms,
            margin=Margin.TWO_WAY,
            vm=50_000,
            nica=150_000,
            minimum_transfer=5_000,
            remargin_days=5,
        )
    return Portfolio(fx, trades, (terms,))


@pytest.mark.parametrize(
    "case_number,rc,addon,ead",
    (
        (1, 60_000, 347_000, 569_000),
        (2, 0, 282_000, 381_000),
        (3, 20_000, 3_841_000, 5_406_000),
        (4, 40_000, 629_000, 936_000),
        (5, 0, 1_401_000, 1_879_000),
    ),
)
def test_cre99_portfolio(case_number, rc, addon, ead):
    (result,) = SaccrEngine().calculate(case(case_number))
    assert result.exposure.replacement_cost == rc
    # The BIS displays portfolio values rounded to the nearest USD thousand.
    assert result.exposure.addon == pytest.approx(addon, abs=500)
    assert result.ead == pytest.approx(ead, abs=500)


def test_cre99_signed_trade_exposure_and_currency_conversion():
    (rates,) = SaccrEngine().calculate(case(1))
    rows = {row.trade_id: row for row in rates.exposure.trades}
    assert [rows[key].supervisory_delta for key in ("IR1", "IR2")] == [1, -1]
    assert rows["IR3"].supervisory_delta == pytest.approx(-0.2694, abs=0.00005)
    assert rows["IR3"].adjusted_notional == pytest.approx(37_428_000, abs=500)
    (credit,) = SaccrEngine().calculate(case(2))
    assert [trade.supervisory_delta for trade in credit.exposure.trades] == [1, -1, 1]


def test_cre99_margined_components():
    (result,) = SaccrEngine().calculate(case(5))
    view = result.exposure
    assert view.mpor_days == 14
    assert view.collateral == 200_000
    assert view.multiplier == pytest.approx(0.958, abs=0.0005)
    assert dict(view.asset_addons)[Asset.COMMODITY] == pytest.approx(1_278_000, abs=500)
    assert result.unmargined is not None
    assert result.unmargined.ead > result.ead
