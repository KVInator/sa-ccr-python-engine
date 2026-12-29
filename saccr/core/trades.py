"""Classify trades and construct supervisory components before margin scaling."""

from dataclasses import dataclass, replace
from math import isfinite

from saccr.core import rules
from saccr.core.domain import (
    Asset,
    OptionPeriod,
    Portfolio,
    Trade,
    require,
)


@dataclass(frozen=True, order=True)
class HedgeKey:
    asset: Asset
    group: str
    treatment: str = "regular"
    basis: tuple[str, ...] = ()


@dataclass(frozen=True)
class RiskClass:
    hedge: HedgeKey
    subset: str
    category: str
    factor: float
    correlation: float | None = None
    volatility: float | None = None
    orientation: int = 1


@dataclass(frozen=True)
class DigitalCollar:
    lower_strike: float
    upper_strike: float
    lower_delta: float
    upper_delta: float
    uncapped_effective_notional: float
    effective_notional_ceiling: float


@dataclass(frozen=True)
class TradeExposure:
    trade_id: str
    component: str
    product: str
    risk: RiskClass
    adjusted_notional: float
    supervisory_delta: float
    maturity_factor: float
    effective_notional: float
    start_years: float | None
    end_years: float | None
    maturity_years: float
    supervisory_duration: float | None = None
    expiry_years: float | None = None
    rate_shift: float = 0.0
    option_type: str | None = None
    underlying: float | None = None
    strike: float | None = None
    attachment: float | None = None
    detachment: float | None = None
    digital: DigitalCollar | None = None


def asset_digital_legs(trade: Trade) -> tuple[Trade, Trade]:
    """Replicate the asset payoff before applying the digital collar to the cash leg."""
    require(trade.product == "digital_asset_option", "expected an asset digital")
    direction = trade.direction
    if trade.option_type == "put":
        direction = "sell" if direction == "buy" else "buy"
    vanilla = replace(trade, product="equity_option", direction=direction, market_value=0.0)
    cash = replace(
        trade,
        product="digital_cash_option",
        quantity=None,
        unit_price=None,
        cash_payout=trade.quantity * trade.strike,
        market_value=0.0,
    )
    return vanilla, cash


class TradeCalculator:
    """Apply product conventions once per trade, before any margin scenarios."""

    @staticmethod
    def _classify(trade: Trade, end_years: float | None) -> RiskClass:
        asset = trade.asset
        risk = "regular" if trade.risk_factor == "spot" else "volatility"
        scale = 1.0 if risk == "regular" else rules.VOLATILITY_MULTIPLIER
        if asset == Asset.RATES:
            bucket = "1" if end_years < 1 else ("2" if end_years <= 5 else "3")
            if trade.product == "basis_swap":
                first, second = sorted((trade.basis_first, trade.basis_second))
                key = HedgeKey(asset, trade.currency, "basis", (first, second))
                orientation = 1 if trade.basis_first == first else -1
                return RiskClass(
                    key,
                    bucket,
                    "rates_basis",
                    rules.RATE_FACTOR * rules.BASIS_MULTIPLIER,
                    orientation=orientation,
                )
            return RiskClass(
                HedgeKey(asset, trade.currency), bucket, "rates", rules.RATE_FACTOR, volatility=0.50
            )
        if asset == Asset.FX:
            first, second = sorted((trade.currency, trade.currency_2))
            group = f"{first}/{second}"
            orientation = 1 if trade.currency == first else -1
            return RiskClass(
                HedgeKey(asset, group),
                group,
                "fx",
                rules.FX_FACTOR,
                volatility=0.15,
                orientation=orientation,
            )
        if asset in {Asset.CREDIT, Asset.EQUITY}:
            index = trade.spec.is_index
            subset = f"{'index' if index else 'single_name'}:{trade.reference}"
            correlation = 0.8 if index else 0.5
            if asset == Asset.CREDIT:
                return RiskClass(
                    HedgeKey(asset, "all"),
                    subset,
                    trade.credit_grade,
                    rules.CREDIT_FACTORS[trade.credit_grade],
                    correlation,
                    0.80 if index else 1.00,
                )
            return RiskClass(
                HedgeKey(asset, "all", risk),
                subset,
                "index" if index else "single_name",
                scale * (0.20 if index else 0.32),
                correlation,
                0.75 if index else 1.20,
            )
        factor, volatility = (0.40, 1.50) if trade.electricity else (0.18, 0.70)
        return RiskClass(
            HedgeKey(asset, trade.commodity_group, risk),
            trade.reference,
            "electricity" if trade.electricity else "other",
            scale * factor,
            0.40,
            volatility,
        )

    @staticmethod
    def _adjusted_notional(trade: Trade, portfolio: Portfolio, duration: float | None) -> float:
        fx = portfolio.fx
        if trade.asset == Asset.FX:
            leg1 = fx.to_reporting(trade.notional, trade.currency)
            leg2 = fx.to_reporting(trade.notional_2, trade.currency_2)
            if trade.currency == fx.reporting_currency:
                return leg2
            if trade.currency_2 == fx.reporting_currency:
                return leg1
            return max(leg1, leg2)
        if duration is not None:
            schedule = portfolio.schedules.get(trade.trade_id)
            amount = schedule.average if schedule else trade.notional
            return fx.to_reporting(amount, trade.currency) * duration
        return fx.to_reporting(trade.quantity * trade.unit_price, trade.currency)

    @staticmethod
    def _option_delta(
        *,
        call: bool,
        bought: bool,
        price: float,
        strike: float,
        expiry: float,
        risk: RiskClass,
    ) -> float:
        require(
            isfinite(price) and isfinite(strike) and price > 0 and strike > 0,
            "supervisory option delta requires positive shifted price and strike",
        )
        return risk.orientation * rules.option_delta(
            call=call,
            bought=bought,
            price=price,
            strike=strike,
            expiry=expiry,
            volatility=risk.volatility,
        )

    @staticmethod
    def _linear_delta(trade: Trade, risk: RiskClass) -> float:
        positive_direction = trade.direction in {
            "pay_fixed",
            "long_first",
            "long",
            "buy_protection",
            "receive_first",
        }
        return (1 if positive_direction else -1) * risk.orientation

    def components(
        self, trade: Trade, periods: list[OptionPeriod], portfolio: Portfolio
    ) -> list[TradeExposure]:
        if trade.spec.form == "asset_digital":
            vanilla, cash = asset_digital_legs(trade)
            return [
                self._trade_exposure(vanilla, "vanilla", portfolio),
                self._trade_exposure(cash, "strike_cash", portfolio),
            ]
        if trade.spec.form != "scheduled":
            return [self._trade_exposure(trade, "trade", portfolio)]
        require(bool(periods), "cap or floor requires an option schedule")
        periods = sorted(periods, key=lambda period: period.start_years)
        require(
            all(left.end_years <= right.start_years for left, right in zip(periods, periods[1:])),
            "cap/floor periods overlap",
        )
        require(
            max(period.maturity_years for period in periods) == trade.maturity_years,
            "cap/floor maturity must match the last component payment",
        )
        return [
            self._trade_exposure(trade, f"period_{index}", portfolio, period)
            for index, period in enumerate(periods, 1)
        ]

    def _trade_exposure(
        self, trade: Trade, component: str, portfolio: Portfolio, period: OptionPeriod | None = None
    ) -> TradeExposure:
        start = period.start_years if period is not None else trade.start_years
        end = period.end_years if period is not None else trade.end_years
        expiry = period.start_years if period is not None else trade.expiry_years
        maturity = period.maturity_years if period is not None else trade.maturity_years
        price = period.underlying if period is not None else trade.underlying
        strike = period.strike if period is not None else trade.strike
        option_type = (
            ("call" if trade.product == "cap" else "put")
            if period is not None
            else trade.option_type
        )
        risk = self._classify(trade, end)
        duration = None
        if trade.asset in {Asset.RATES, Asset.CREDIT}:
            duration = rules.supervisory_duration(start, end)
        shift = (
            portfolio.rate_shifts.get(trade.currency, 0.0) if trade.asset == Asset.RATES else 0.0
        )
        attachment, detachment, digital = None, None, None
        if trade.spec.form == "digital":
            notional, delta, digital = self._cash_digital(trade, risk, portfolio)
        else:
            if period is None:
                notional = self._adjusted_notional(trade, portfolio, duration)
            else:
                notional = portfolio.fx.to_reporting(period.notional, trade.currency) * duration
            if trade.spec.form == "tranche":
                attachment, detachment = trade.attachment, trade.detachment
                if trade.product == "nth_to_default":
                    attachment = (trade.default_order - 1) / trade.basket_size
                    detachment = trade.default_order / trade.basket_size
                delta = rules.tranche_delta(
                    attachment, detachment, trade.direction == "buy_protection"
                )
            elif option_type is not None:
                delta = self._option_delta(
                    call=option_type == "call",
                    bought=trade.direction == "buy",
                    price=price + shift,
                    strike=strike + shift,
                    expiry=expiry,
                    risk=risk,
                )
            else:
                delta = self._linear_delta(trade, risk)
        effective = notional * delta
        require(isfinite(effective) and isfinite(notional), "effective notional overflow")
        return TradeExposure(
            trade.trade_id,
            component,
            trade.product,
            risk,
            notional,
            delta,
            1.0,
            effective,
            start,
            end,
            maturity,
            duration,
            expiry,
            shift,
            option_type,
            price,
            strike,
            attachment,
            detachment,
            digital,
        )

    @staticmethod
    def _cash_digital(
        trade: Trade, risk: RiskClass, portfolio: Portfolio
    ) -> tuple[float, float, DigitalCollar]:
        strike = trade.strike
        lower, upper = 0.95 * strike, 1.05 * strike
        require(
            trade.underlying > 0 and isfinite(upper) and 0 < lower < upper,
            "cash digital requires positive underlying and distinct collar strikes",
        )
        call, bought = trade.option_type == "call", trade.direction == "buy"
        low = rules.option_delta(
            call=call,
            bought=bought == call,
            price=trade.underlying,
            strike=lower,
            expiry=trade.expiry_years,
            volatility=risk.volatility,
        )
        high = rules.option_delta(
            call=call,
            bought=bought != call,
            price=trade.underlying,
            strike=upper,
            expiry=trade.expiry_years,
            volatility=risk.volatility,
        )
        payout = portfolio.fx.to_reporting(trade.cash_payout, trade.currency)
        adjusted = payout * (trade.underlying / (upper - lower))
        ceiling = payout / risk.factor
        result = DigitalCollar(lower, upper, low, high, adjusted * (low + high), ceiling)
        return adjusted, low + high, result
