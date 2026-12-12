"""Bilateral legal sets and variation margin coverage under CRE52.74–76."""

from collections import defaultdict
from dataclasses import dataclass
from math import fsum, isfinite

from . import rules
from .collateral import CollateralInventory, CollateralValue
from .domain import CollateralPosition, InputError, NettingTerms, Portfolio, require
from .engine import Exposure, LegalSet, SaccrEngine, _unique_by_id


@dataclass(frozen=True)
class Membership:
    trade_id: str
    agreement_id: str | None = None


@dataclass(frozen=True)
class AgreementBook:
    """Legal terms live in portfolio. Agreement and collateral keys use agreement IDs."""

    portfolio: Portfolio
    agreements: tuple[NettingTerms, ...]
    memberships: tuple[Membership, ...]
    collateral: tuple[CollateralPosition, ...] = ()


@dataclass(frozen=True)
class AddonGroup:
    name: str
    risk: Exposure
    allocated: float | None = None


@dataclass(frozen=True)
class AgreementExposure:
    unit: str
    balances: dict[str, CollateralValue]
    groups: tuple[AddonGroup, ...]
    replacement_cost: float
    multiplier: float | None
    pfe: float
    cap: Exposure | None = None
    cap_balances: dict[str, CollateralValue] | None = None

    @property
    def before_cap(self) -> float:
        return rules.ALPHA * (self.replacement_cost + self.pfe)

    @property
    def ead(self) -> float:
        return min(self.before_cap, self.cap.ead) if self.cap else self.before_cap


class AgreementEngine(SaccrEngine):
    def evaluate(self, book: AgreementBook) -> tuple[AgreementExposure, ...]:
        try:
            results = self._units(book)
            require(isfinite(fsum(r.ead for r in results)), "agreement exposure overflow")
            return results
        except OverflowError as exc:
            raise InputError("agreement inputs exceed floating-point range") from exc

    def _units(self, book: AgreementBook) -> tuple[AgreementExposure, ...]:
        portfolio = book.portfolio
        require(not portfolio.collateral, "assign collateral directly to agreements")
        require(
            not any(t.premium_treatment for t in portfolio.trades),
            "standalone premium election in agreement book",
        )
        sets, _ = self._prepare(portfolio)
        agreements = _unique_by_id(book.agreements, "netting_set_id")
        for a in agreements.values():
            require(
                a.margin.is_margined and a.enforceable_netting,
                f"{a.netting_set_id}: require recognised VM agreement",
            )
        inventory = CollateralInventory(book.collateral, agreements, portfolio.fx)
        membership = {m.trade_id: m.agreement_id for m in book.memberships}
        require(
            len(membership) == len(book.memberships)
            and membership.keys() == {t.trade_id for t in portfolio.trades},
            "each trade needs exactly one membership row",
        )
        owners: dict[str, list[LegalSet]] = defaultdict(list)
        coverage = {}
        for row in sets:
            terms = row.terms
            key = terms.netting_set_id
            require(
                terms == NettingTerms(terms.counterparty_id, key, terms.enforceable_netting),
                f"{key}: supply margin terms only on agreements",
            )
            ids = {membership[t.trade_id] for t in row.trades}
            coverage[key] = ids
            for name in ids - {None}:
                require(
                    name in agreements
                    and agreements[name].counterparty_id == terms.counterparty_id,
                    f"{key}: unknown or cross-counterparty agreement {name}",
                )
                owners[name].append(row)
        require(owners.keys() == agreements.keys(), "unused agreement")
        results = []
        for row in sets:
            ids = coverage[row.terms.netting_set_id]
            require(
                all(len(owners[k]) == 1 for k in ids if k),
                "shared agreement requires complete legal sets",
            )
            terms = {k: agreements[k] for k in sorted(ids - {None})}
            results.append(self._within(row, terms, membership, inventory))
        return tuple(results)

    def _within(
        self,
        row: LegalSet,
        agreements: dict[str, NettingTerms],
        membership: dict[str, str | None],
        inventory: CollateralInventory,
    ) -> AgreementExposure:
        longest = max(t.maturity_years for t in row.trades)
        days = {k: self._mpor_days(a, len(row.trades)) for k, a in agreements.items()}
        balances = {k: inventory.value(a, days[k], longest) for k, a in agreements.items()}
        partitions = defaultdict(list)
        for component in row.components:
            partitions[days.get(membership[component.trade_id])].append(component)
        groups = tuple(
            AddonGroup(
                f"{d} bd" if d else "Unmargined",
                self._exposure(row.terms, 0.0, partitions[d], d, CollateralValue(0, 0)),
            )
            for d in sorted(partitions, key=lambda x: x or 0)
        )
        unsecured = row.market_value - fsum(c.net for c in balances.values())
        floor = fsum(
            a.threshold + a.minimum_transfer - balances[k].nica for k, a in agreements.items()
        )
        addon = fsum(g.risk.addon for g in groups)
        multiplier = rules.multiplier(unsecured, addon)
        cap = cap_balances = None
        if agreements:
            cap_balances = {k: inventory.value(a, None, longest) for k, a in agreements.items()}
            collateral = CollateralValue(
                fsum(c.vm for c in cap_balances.values()),
                fsum(c.nica for c in cap_balances.values()),
            )
            cap = self._exposure(row.terms, row.market_value, row.components, None, collateral)
        return AgreementExposure(
            "Set " + row.terms.netting_set_id,
            balances,
            groups,
            max(0.0, unsecured, floor),
            multiplier,
            multiplier * addon,
            cap,
            cap_balances,
        )
