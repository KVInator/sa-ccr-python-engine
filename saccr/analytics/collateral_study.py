"""Controlled collateral comparison on one synthetic rates netting set."""

from dataclasses import replace
from datetime import date
from enum import Enum

from saccr.analytics.scenarios import ExposureStudy, MarginShocks, Scenario
from saccr.core.domain import CollateralPosition, FxSnapshot, Margin, NettingTerms, Portfolio, Trade
from saccr.reporting.io import LoadedPortfolio, parse_portfolio, portfolio_files
from saccr.reporting.report import Record


class CollateralCase(str, Enum):
    CASH = "cash"
    BOND = "bond"
    FX_BOND = "fx-bond"

    @property
    def label(self) -> str:
        return {
            CollateralCase.CASH: "USD cash",
            CollateralCase.BOND: "USD sovereign bond",
            CollateralCase.FX_BOND: "EUR sovereign bond",
        }[self]


def collateral_source(case: CollateralCase) -> LoadedPortfolio:
    """Match gross collateral in USD while varying security and currency haircuts."""
    fx = FxSnapshot(date(2026, 12, 4), "USD", {"USD": 1.0, "EUR": 1.25})
    trade = Trade(
        "IRS-1",
        "CP-1",
        "NS-1",
        "irs",
        "pay_fixed",
        1_100_000.0,
        1.0,
        "USD",
        notional=10_000_000.0,
        start_years=0.0,
        end_years=1.0,
    )
    terms = NettingTerms(
        "CP-1",
        "NS-1",
        True,
        Margin.TWO_WAY,
        threshold=100_000.0,
        exposure_currency="USD",
    )
    position = CollateralPosition("VM-1", "NS-1", "USD", "received", "vm", 1_000_000.0)
    if case is not CollateralCase.CASH:
        position = replace(
            position,
            kind="sovereign_bond",
            issuer="Synthetic sovereign",
            rating="AAA",
            residual_maturity_years=2.0,
        )
    if case is CollateralCase.FX_BOND:
        position = replace(position, currency="EUR", market_value=800_000.0)
    portfolio = Portfolio(fx, (trade,), (terms,), collateral=(position,))
    return parse_portfolio(portfolio_files(portfolio))


class CollateralStudy:
    def __init__(self, shocks: MarginShocks = MarginShocks()) -> None:
        self.cases = {
            case: ExposureStudy(collateral_source(case), shocks) for case in CollateralCase
        }

    def rows(self, scenario: Scenario = Scenario.BASE) -> list[Record]:
        rows: list[Record] = []
        cash_ead = self.cases[CollateralCase.CASH].run(scenario).ead
        for case, study in self.cases.items():
            (result,) = study.run(scenario).results
            view = result.exposure
            (position,) = view.collateral_value.items
            rows.append(
                {
                    "case": case.label,
                    "gross": position.signed_gross,
                    "haircut": position.applied_haircut,
                    "recognised": view.collateral,
                    "replacement_cost": view.replacement_cost,
                    "pfe": view.pfe,
                    "final_ead": result.ead,
                    "ead_change": result.ead - cash_ead,
                }
            )
        return rows
