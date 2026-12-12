"""Matched swaps under different legal and margin relationships."""

from dataclasses import replace
from datetime import date
from enum import Enum
from math import fsum

from .agreements import AgreementBook, AgreementEngine, Membership
from .domain import CollateralPosition, FxSnapshot, Margin, NettingTerms, Portfolio, Trade
from .io import AgreementSource, agreement_files, parse_agreements
from .report import Record


class AgreementCase(str, Enum):
    SINGLE = "One agreement"
    SAME = "Two agreements, 10 / 10 bd"
    SPLIT = "Two agreements, 10 / 20 bd"
    MIXED = "One uncovered swap"
    RECEIVED = "Shared, received"
    POSTED = "Shared, posted"
    EXCESS = "Shared, excess posted"


def agreement_source(case: AgreementCase) -> AgreementSource:
    shared = case in {AgreementCase.RECEIVED, AgreementCase.POSTED, AgreementCase.EXCESS}
    split = case in {AgreementCase.SAME, AgreementCase.SPLIT}
    fx = FxSnapshot(date(2026, 12, 4), "USD", {"USD": 1.0})
    first = Trade(
        "Pay",
        "CP",
        "A",
        "irs",
        "pay_fixed",
        120000.0,
        1.0,
        "USD",
        notional=12e6,
        start_years=0.0,
        end_years=1.0,
    )
    second = replace(
        first,
        trade_id="Receive",
        netting_set_id="B" if shared else "A",
        direction="receive_fixed",
        market_value=-40000.0,
        notional=4e6,
    )
    legal = tuple(NettingTerms("CP", k, True) for k in (("A", "B") if shared else ("A",)))
    terms = NettingTerms("CP", "VM1", True, Margin.TWO_WAY, exposure_currency="USD")
    amount = {AgreementCase.POSTED: -20000.0, AgreementCase.EXCESS: -60000.0}.get(case, 60000.0)
    position = CollateralPosition(
        "Cash1", "VM1", "USD", "received" if amount > 0 else "posted", "vm", abs(amount)
    )
    agreements = (terms,)
    positions = (position,)
    if split:
        agreements += (
            replace(
                terms,
                netting_set_id="VM2",
                estimated_mpor_days=20 if case is AgreementCase.SPLIT else 10,
            ),
        )
        positions = (
            replace(position, market_value=80000.0),
            replace(
                position,
                collateral_id="Cash2",
                netting_set_id="VM2",
                direction="posted",
                market_value=20000.0,
            ),
        )
    second_owner = None if case is AgreementCase.MIXED else ("VM2" if split else "VM1")
    book = AgreementBook(
        Portfolio(fx, (first, second), legal),
        agreements,
        (Membership("Pay", "VM1"), Membership("Receive", second_owner)),
        positions,
    )
    return parse_agreements(agreement_files(book))


class AgreementRun:
    def __init__(self, source: AgreementSource):
        self.source = source
        self.results = AgreementEngine().evaluate(source.book)

    @property
    def ead(self) -> float:
        return fsum(r.ead for r in self.results)

    def units(self) -> list[Record]:
        return [
            dict(
                unit=r.unit,
                mark=fsum(g.market_value for g in r.groups),
                collateral=fsum(c.net for c in r.balances.values()),
                rc=r.replacement_cost,
                addon=fsum(g.risk.addon for g in r.groups),
                multiplier=r.multiplier,
                pfe=r.pfe,
                before_cap=r.before_cap,
                cap=r.cap.ead if r.cap else None,
                ead=r.ead,
            )
            for r in self.results
        ]

    def groups(self) -> list[Record]:
        rows = []
        for r in self.results:
            for group in r.groups:
                mult = r.multiplier if r.multiplier is not None else group.multiplier
                rows.append(
                    dict(
                        unit=r.unit,
                        group=group.name,
                        mark=group.market_value,
                        allocated=group.allocated,
                        addon=group.risk.addon,
                        multiplier=mult,
                        pfe=mult * group.risk.addon,
                    )
                )
        return rows

    def coverage(self) -> list[Record]:
        book = self.source.book
        membership = {m.trade_id: m.agreement_id for m in book.memberships}
        groups = {
            t.trade_id: (r.unit, g.name)
            for r in self.results
            for g in r.groups
            for t in g.risk.trades
        }
        return [
            dict(
                trade=t.trade_id,
                legal_set=t.netting_set_id,
                agreement=membership[t.trade_id],
                unit=groups[t.trade_id][0],
                group=groups[t.trade_id][1],
                mark=t.market_value,
            )
            for t in book.portfolio.trades
        ]


class AgreementStudy:
    def __init__(self):
        self.cases = {case: AgreementRun(agreement_source(case)) for case in AgreementCase}

    def rows(self) -> list[Record]:
        return [dict(case=case.value, **run.units()[0]) for case, run in self.cases.items()]
