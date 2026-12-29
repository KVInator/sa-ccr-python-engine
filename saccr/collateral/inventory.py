"""Basel supervisory collateral valuation and signed VM/NICA reconciliation."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from math import fsum, sqrt

from saccr.core.domain import (
    SOVEREIGN_RATINGS,
    CollateralPosition,
    FxSnapshot,
    Margin,
    NettingTerms,
    require,
)
from saccr.core.rules import BUSINESS_DAYS_IN_YEAR

REFERENCE_DAYS = 10
FX_HAIRCUT = 0.08


def _security_haircut(position: CollateralPosition) -> float:
    if position.kind == "cash":
        return 0.0
    # CRE22.49 sovereign columns. The 3–5 and 5–10 year rates coincide.
    maturity = position.residual_maturity_years
    bucket = sum(maturity > boundary for boundary in (1, 3, 10))
    rates = ((0.005, 0.02, 0.04, 0.12), (0.01, 0.03, 0.06, 0.20), (0.15,) * 4)
    return next(
        row[bucket] for ratings, row in zip(SOVEREIGN_RATINGS, rates) if position.rating in ratings
    )


@dataclass(frozen=True)
class CollateralItemValue:
    position: CollateralPosition
    signed_gross: float
    signed_adjusted: float
    treatment: str
    exposure_currency: str
    reporting_per_unit: float
    haircut_days: float
    security_haircut_10d: float
    fx_haircut_10d: float
    applied_haircut: float


@dataclass(frozen=True)
class CollateralValue:
    vm: float
    nica: float
    items: tuple[CollateralItemValue, ...] = ()

    @property
    def net(self) -> float:
        return self.vm + self.nica


class CollateralInventory:
    """Validate inventory ownership and value each position from the bank's perspective."""

    def __init__(
        self,
        positions: tuple[CollateralPosition, ...],
        terms: Mapping[str, NettingTerms],
        fx: FxSnapshot,
    ) -> None:
        self._fx = fx
        self._by_set: dict[str, list[CollateralPosition]] = defaultdict(list)
        seen: set[str] = set()
        for position in positions:
            identifier = position.collateral_id
            require(identifier not in seen, f"duplicate collateral_id {identifier!r}")
            seen.add(identifier)
            owner = terms.get(position.netting_set_id)
            require(
                owner is not None, f"{identifier}: unknown netting set {position.netting_set_id}"
            )
            self._check_terms(position, owner)
            require(
                position.currency in fx.rates,
                f"{identifier}: missing FX rate for {position.currency}",
            )
            self._by_set[position.netting_set_id].append(position)

    @staticmethod
    def _check_terms(position: CollateralPosition, terms: NettingTerms) -> None:
        identifier = position.collateral_id
        require(
            terms.vm == terms.nica == 0,
            f"{terms.netting_set_id}: inventory cannot overlap scalar VM or NICA",
        )
        require(terms.exposure_currency is not None, f"{identifier}: exposure_currency is required")
        if position.purpose == "vm":
            permitted = {
                Margin.NONE: (),
                Margin.TWO_WAY: ("posted", "received"),
                Margin.COUNTERPARTY_POSTS: ("received",),
                Margin.BANK_POSTS: ("posted",),
            }
            require(
                position.direction in permitted[terms.margin],
                f"{identifier}: VM direction is incompatible with {terms.margin.value}",
            )

    def value(
        self, terms: NettingTerms, mpor_days: int | None, longest_trade_years: float
    ) -> CollateralValue:
        positions = self._by_set.get(terms.netting_set_id)
        if not positions:
            return CollateralValue(terms.vm, terms.nica)
        # CRE52.10 FAQ1 specifies N_R for the unmargined CRE22.59 scaling.
        if mpor_days is None:
            revaluation_days = max(1.0, min(longest_trade_years, 1.0) * BUSINESS_DAYS_IN_YEAR)
            haircut_days = revaluation_days + REFERENCE_DAYS - 1
        else:
            haircut_days = mpor_days
        items = tuple(
            self._value_item(position, terms.exposure_currency, haircut_days)
            for position in positions
        )
        return CollateralValue(
            fsum(item.signed_adjusted for item in items if item.position.purpose == "vm"),
            fsum(item.signed_adjusted for item in items if item.position.purpose == "independent"),
            items,
        )

    def _value_item(
        self, position: CollateralPosition, exposure_currency: str, haircut_days: float
    ) -> CollateralItemValue:
        gross = self._fx.to_reporting(position.market_value, position.currency)
        signed = -gross if position.direction == "posted" else gross
        security = _security_haircut(position)
        fx = FX_HAIRCUT if position.currency != exposure_currency else 0.0
        haircut = min(1.0, (security + fx) * sqrt(haircut_days / REFERENCE_DAYS))
        excluded = position.direction == "posted" and position.segregated
        return CollateralItemValue(
            position=position,
            signed_gross=signed,
            signed_adjusted=0.0 if excluded else signed - gross * haircut,
            treatment="posted segregated ICA" if excluded else "recognised",
            exposure_currency=exposure_currency,
            reporting_per_unit=self._fx.rates[position.currency],
            haircut_days=haircut_days,
            security_haircut_10d=security,
            fx_haircut_10d=fx,
            applied_haircut=0.0 if excluded else haircut,
        )
