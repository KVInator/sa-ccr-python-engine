"""One calculation path from trade economics to netting-set exposure."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from math import fsum, hypot, isfinite, sqrt
from typing import TypeVar

from saccr.collateral.inventory import CollateralInventory, CollateralValue
from saccr.core import rules
from saccr.core.domain import (
    Asset,
    InputError,
    Margin,
    NettingTerms,
    OptionPeriod,
    Portfolio,
    PremiumPayment,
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


@dataclass(frozen=True)
class SubsetExposure:
    hedge: HedgeKey
    subset: str
    effective_notional: float
    supervisory_factor: float
    signed_addon: float
    correlation: float | None


@dataclass(frozen=True)
class HedgeExposure:
    key: HedgeKey
    addon: float


@dataclass(frozen=True)
class AddonRisk:
    trades: tuple[TradeExposure, ...]
    subsets: tuple[SubsetExposure, ...]
    hedges: tuple[HedgeExposure, ...]
    asset_addons: tuple[tuple[Asset, float], ...]
    addon: float


@dataclass(frozen=True)
class Exposure:
    market_value: float
    collateral_value: CollateralValue
    replacement_cost: float
    asset_addons: tuple[tuple[Asset, float], ...]
    addon: float
    multiplier: float
    pfe: float
    ead: float
    mpor_days: int | None
    trades: tuple[TradeExposure, ...]
    subsets: tuple[SubsetExposure, ...]
    hedges: tuple[HedgeExposure, ...]

    @property
    def collateral(self) -> float:
        return self.collateral_value.net


@dataclass(frozen=True)
class NettingSetExposure:
    terms: NettingTerms
    exposure: Exposure
    ead: float
    unmargined: Exposure | None = None
    premium_ceiling: float | None = None
    binding_cap: str | None = None


PortfolioRow = TypeVar("PortfolioRow", Trade, NettingTerms)


def _unique_by_id(items: Iterable[PortfolioRow], field: str) -> dict[str, PortfolioRow]:
    result: dict[str, PortfolioRow] = {}
    for value in items:
        identifier = getattr(value, field)
        require(identifier not in result, f"duplicate {field} {identifier!r}")
        result[identifier] = value
    return result


@dataclass(frozen=True)
class LegalSet:
    terms: NettingTerms
    trades: list[Trade]
    components: list[TradeExposure]
    market_value: float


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


class SaccrEngine:
    """Evaluate a bilateral portfolio using the Basel CRE52 parameter set."""

    def calculate(self, portfolio: Portfolio) -> tuple[NettingSetExposure, ...]:
        try:
            return self._calculate(portfolio)
        except OverflowError as exc:
            raise InputError("portfolio amounts exceed floating-point range") from exc

    def _calculate(self, portfolio: Portfolio) -> tuple[NettingSetExposure, ...]:
        sets, premiums = self._prepare(portfolio)
        inventory = CollateralInventory(
            portfolio.collateral,
            {row.terms.netting_set_id: row.terms for row in sets},
            portfolio.fx,
        )
        results = []
        for row in sets:
            terms, set_trades = row.terms, row.trades
            market_value, components = row.market_value, row.components
            mpor = self._mpor_days(terms, len(set_trades))
            longest = max(trade.maturity_years for trade in set_trades)
            exposure = self._exposure(
                terms, market_value, components, mpor, inventory.value(terms, mpor, longest)
            )
            unmargined = (
                self._exposure(
                    terms, market_value, components, None, inventory.value(terms, None, longest)
                )
                if mpor is not None
                else None
            )
            ead = exposure.ead
            binding = None
            if unmargined and unmargined.ead < ead:
                ead = unmargined.ead
                binding = "unmargined_ead"
            premium_ceiling = None
            for trade in set_trades:
                if trade.premium_treatment:
                    premium_ceiling = self._premium_ceiling(trade, terms, premiums[trade.trade_id])
                    if premium_ceiling < ead:
                        ead = premium_ceiling
                        binding = trade.premium_treatment
            results.append(
                NettingSetExposure(terms, exposure, ead, unmargined, premium_ceiling, binding)
            )
        return tuple(results)

    def _prepare(
        self, portfolio: Portfolio
    ) -> tuple[list[LegalSet], dict[str, list[PremiumPayment]]]:
        """Validate legal membership and decompose trades before applying margin terms."""
        require(bool(portfolio.trades), "portfolio must contain at least one trade")
        by_trade = _unique_by_id(portfolio.trades, "trade_id")
        by_set = _unique_by_id(portfolio.netting_sets, "netting_set_id")
        trades: dict[str, list[Trade]] = defaultdict(list)
        periods: dict[str, list[OptionPeriod]] = defaultdict(list)
        premiums: dict[str, list[PremiumPayment]] = defaultdict(list)
        commodity_types: dict[str, tuple[str, bool]] = {}

        for trade in portfolio.trades:
            terms = by_set.get(trade.netting_set_id)
            require(
                terms is not None, f"{trade.trade_id}: unknown netting set {trade.netting_set_id}"
            )
            require(
                terms.counterparty_id == trade.counterparty_id,
                f"{trade.trade_id}: counterparty differs from netting-set terms",
            )
            trades[trade.netting_set_id].append(trade)
            if trade.asset == Asset.COMMODITY:
                classification = (trade.commodity_group, trade.electricity)
                previous = commodity_types.setdefault(trade.reference, classification)
                require(
                    previous == classification,
                    f"{trade.trade_id}: inconsistent classification for {trade.reference}",
                )
        require(by_set.keys() == trades.keys(), "netting sets must each contain at least one trade")
        for period in portfolio.option_periods:
            trade = by_trade.get(period.trade_id)
            require(
                trade is not None and trade.spec.form == "scheduled",
                f"{period.trade_id}: option period requires a cap or floor parent",
            )
            periods[period.trade_id].append(period)
        for payment in portfolio.premium_payments:
            trade = by_trade.get(payment.trade_id)
            require(
                trade is not None and trade.premium_treatment is not None,
                f"{payment.trade_id}: premium schedule requires a selected treatment",
            )
            premiums[payment.trade_id].append(payment)

        sets = []
        for set_id, terms in sorted(by_set.items()):
            set_trades = sorted(trades[set_id], key=lambda trade: trade.trade_id)
            require(
                terms.enforceable_netting or len(set_trades) == 1,
                f"{set_id}: a set without recognised netting must contain exactly one trade",
            )
            components = []
            for trade in set_trades:
                try:
                    components.extend(self._components(trade, periods[trade.trade_id], portfolio))
                except InputError as exc:
                    raise InputError(f"{trade.trade_id}: {exc}") from exc
            market_value = fsum(trade.market_value for trade in set_trades)
            sets.append(LegalSet(terms, set_trades, components, market_value))
        return sets, premiums

    @staticmethod
    def _mpor_days(terms: NettingTerms, trade_count: int) -> int | None:
        if not terms.margin.is_margined:
            return None
        floor = 9 + terms.remargin_days
        if trade_count > 5_000 or terms.hard_to_replace:
            floor = max(floor, 20)
        if terms.qualifying_disputes > 2:
            floor *= 2
        return max(floor, terms.estimated_mpor_days)

    @staticmethod
    def _premium_ceiling(
        trade: Trade, terms: NettingTerms, payments: list[PremiumPayment]
    ) -> float:
        require(
            terms.margin == Margin.NONE and not terms.enforceable_netting,
            f"{trade.trade_id}: premium treatment requires a standalone unmargined trade",
        )
        require(bool(payments), f"{trade.trade_id}: premium schedule is required")
        if trade.premium_treatment == "sold_option_zero":
            require(
                trade.spec.form in {"option", "scheduled", "digital", "asset_digital"}
                and trade.direction == "sell"
                and all(p.paid for p in payments)
                and trade.remaining_payment_obligation is False,
                f"{trade.trade_id}: zero EAD requires a sold option with paid premium "
                "and no remaining counterparty obligation",
            )
            return 0.0
        require(
            trade.asset == Asset.CREDIT
            and trade.spec.form in {"linear", "tranche"}
            and trade.direction == "sell_protection",
            f"{trade.trade_id}: unpaid premium cap requires sold credit protection",
        )
        return fsum(payment.amount for payment in payments if not payment.paid)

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

    def _components(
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

    @staticmethod
    def _exposure(
        terms: NettingTerms,
        market_value: float,
        components: list[TradeExposure],
        mpor_days: int | None,
        collateral: CollateralValue,
    ) -> Exposure:
        risk = SaccrEngine._addon_risk(components, mpor_days)
        addon = risk.addon
        unsecured_value = market_value - collateral.net
        rc = max(unsecured_value, 0.0)
        if mpor_days is not None:
            rc = max(rc, terms.threshold + terms.minimum_transfer - collateral.nica)
        multiplier = rules.multiplier(unsecured_value, addon)
        pfe = addon * multiplier
        ead = rules.ALPHA * (rc + pfe)
        require(
            isfinite(unsecured_value) and isfinite(ead),
            f"{terms.netting_set_id}: exposure overflow",
        )
        return Exposure(
            market_value,
            collateral,
            rc,
            risk.asset_addons,
            addon,
            multiplier,
            pfe,
            ead,
            mpor_days,
            risk.trades,
            risk.subsets,
            risk.hedges,
        )

    @staticmethod
    def _addon_risk(components: list[TradeExposure], mpor_days: int | None) -> AddonRisk:
        trades = []
        for row in components:
            factor = rules.maturity_factor(row.maturity_years, mpor_days)
            effective = row.effective_notional * factor
            digital = row.digital
            if digital is not None:
                ceiling = digital.effective_notional_ceiling
                digital = replace(digital, uncapped_effective_notional=effective)
                effective = max(-ceiling, min(ceiling, effective))
            require(isfinite(effective), f"{row.trade_id}: effective notional overflow")
            trades.append(
                replace(row, maturity_factor=factor, effective_notional=effective, digital=digital)
            )
        subsets, hedges = SaccrEngine._aggregate(trades)
        asset_addons = tuple(
            (asset, fsum(hedge.addon for hedge in hedges if hedge.key.asset == asset))
            for asset in Asset
        )
        addon = fsum(value for _, value in asset_addons)
        return AddonRisk(tuple(trades), subsets, hedges, asset_addons, addon)

    @staticmethod
    def _aggregate(
        trades: list[TradeExposure],
    ) -> tuple[tuple[SubsetExposure, ...], tuple[HedgeExposure, ...]]:
        groups: dict[tuple[HedgeKey, str], list[TradeExposure]] = defaultdict(list)
        by_hedge: dict[HedgeKey, list[SubsetExposure]] = defaultdict(list)
        for trade in trades:
            groups[trade.risk.hedge, trade.risk.subset].append(trade)
        for (hedge, subset), rows in sorted(groups.items()):
            categories = {row.risk.category for row in rows}
            require(len(categories) == 1, f"{hedge.group}/{subset}: inconsistent classification")
            risk = rows[0].risk
            effective = fsum(row.effective_notional for row in rows)
            by_hedge[hedge].append(
                SubsetExposure(
                    hedge, subset, effective, risk.factor, effective * risk.factor, risk.correlation
                )
            )
        return (
            tuple(row for rows in by_hedge.values() for row in rows),
            tuple(HedgeExposure(key, _hedge_addon(key, rows)) for key, rows in by_hedge.items()),
        )


def _hedge_addon(key: HedgeKey, rows: list[SubsetExposure]) -> float:
    if key.asset == Asset.RATES:
        amounts = {row.subset: row.signed_addon for row in rows}
        scale = max(abs(value) for value in amounts.values())
        if scale == 0:
            return 0.0
        first, second, third = (amounts.get(bucket, 0.0) / scale for bucket in ("1", "2", "3"))
        return scale * sqrt(
            fsum(
                (
                    first**2,
                    second**2,
                    third**2,
                    1.4 * first * second,
                    1.4 * second * third,
                    0.6 * first * third,
                )
            )
        )
    if key.asset == Asset.FX:
        return abs(rows[0].signed_addon)
    systematic = fsum(row.correlation * row.signed_addon for row in rows)
    idiosyncratic = [sqrt(1 - row.correlation**2) * row.signed_addon for row in rows]
    return hypot(systematic, *idiosyncratic)
