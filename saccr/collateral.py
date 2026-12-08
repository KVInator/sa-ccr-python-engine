"""Reconcile itemised collateral to signed VM and NICA."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from math import fsum

from .domain import CollateralPosition, FxSnapshot, Margin, NettingTerms, require


@dataclass(frozen=True)
class CollateralItemValue:
    position: CollateralPosition
    signed_gross: float
    signed_adjusted: float
    treatment: str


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
        require(
            position.currency == terms.exposure_currency,
            f"{identifier}: cash must match the exposure currency",
        )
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

    def value(self, terms: NettingTerms) -> CollateralValue:
        positions = self._by_set.get(terms.netting_set_id)
        if not positions:
            return CollateralValue(terms.vm, terms.nica)
        items = tuple(self._value_item(position) for position in positions)
        return CollateralValue(
            fsum(item.signed_adjusted for item in items if item.position.purpose == "vm"),
            fsum(item.signed_adjusted for item in items if item.position.purpose == "independent"),
            items,
        )

    def _value_item(self, position: CollateralPosition) -> CollateralItemValue:
        gross = self._fx.to_reporting(position.market_value, position.currency)
        signed = -gross if position.direction == "posted" else gross
        if position.direction == "posted" and position.segregated:
            return CollateralItemValue(position, signed, 0.0, "posted segregated ICA")
        return CollateralItemValue(position, signed, signed, "recognised")
