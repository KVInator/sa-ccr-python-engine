"""One calculation path from trade economics to netting-set exposure."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from math import fsum, isfinite
from typing import TypeVar

from saccr.collateral.inventory import CollateralInventory, CollateralValue
from saccr.core import rules
from saccr.core.aggregation import HedgeExposure, SubsetExposure, addon_risk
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
from saccr.core.trades import TradeCalculator, TradeExposure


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


class SaccrEngine:
    """Evaluate a bilateral portfolio using the Basel CRE52 parameter set."""

    def __init__(self) -> None:
        self._trades = TradeCalculator()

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
                    components.extend(
                        self._trades.components(trade, periods[trade.trade_id], portfolio)
                    )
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
    def _exposure(
        terms: NettingTerms,
        market_value: float,
        components: list[TradeExposure],
        mpor_days: int | None,
        collateral: CollateralValue,
    ) -> Exposure:
        risk = addon_risk(components, mpor_days)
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
