"""Matched single-trade portfolios for schedule and option diagnostics."""

import json
from dataclasses import replace
from datetime import date
from importlib.resources import files
from math import fsum
from pathlib import Path

from saccr.analytics.scenarios import ExposureStudy
from saccr.core.domain import (
    ExerciseDate,
    FxSnapshot,
    NettingTerms,
    NotionalPeriod,
    Portfolio,
    Trade,
    require,
)
from saccr.core.engine import asset_digital_legs
from saccr.reporting.io import LoadedPortfolio, parse_portfolio, portfolio_files
from saccr.reporting.report import Record


def instrument_portfolio() -> Portfolio:
    """Zero marks and separate unmargined sets isolate the add-on of each trade."""
    trades = []
    periods = []
    dates = []
    for product, label, direction in (
        ("irs", "Swap", "pay_fixed"),
        ("cds", "CDS", "buy_protection"),
    ):
        for profile, amounts in (
            ("Level", (8, 8, 8)),
            ("Amortising", (12, 8, 4)),
            ("Accreting", (4, 8, 12)),
        ):
            name = f"{label} · {profile}"
            trade = Trade(
                name,
                "Example",
                name,
                product,
                direction,
                0.0,
                5.0,
                "USD",
                start_years=0.0,
                end_years=5.0,
                reference="Entity A" if product == "cds" else None,
                credit_grade="BBB" if product == "cds" else None,
            )
            trades.append(trade)
            for start, end, amount in zip((0.0, 1.0, 3.0), (1.0, 3.0, 5.0), amounts):
                periods.append(NotionalPeriod(name, start, end, amount * 1e6))

    for label, start, expiry in (("Early", 1.0, 1.0), ("Late", 4.0, 4.0), ("Bermudan", 1.0, 4.0)):
        name = f"Swaption · {label}"
        trades.append(
            Trade(
                name,
                "Example",
                name,
                "swaption",
                "buy",
                0.0,
                6.0,
                "USD",
                notional=8e6,
                start_years=start,
                end_years=6.0,
                underlying=0.04,
                strike=0.04,
                option_type="call",
                expiry_years=expiry,
                settlement="physical",
                exercise_style="bermudan" if label == "Bermudan" else "european",
            )
        )
        if label == "Bermudan":
            dates.extend(ExerciseDate(name, float(i)) for i in range(1, 5))

    for style in ("european", "american", "bermudan", "asian"):
        name = f"Equity · {style.title()}"
        trades.append(
            Trade(
                name,
                "Example",
                name,
                "equity_option",
                "buy",
                0.0,
                1.0,
                "USD",
                quantity=10000.0,
                unit_price=100.0,
                underlying=90.0 if style == "asian" else 100.0,
                strike=100.0,
                expiry_years=1.0,
                reference="Share A",
                option_type="call",
                exercise_style=style,
            )
        )
        if style == "bermudan":
            dates.extend(ExerciseDate(name, i / 4) for i in range(1, 5))

    for kind in ("call", "put"):
        name = f"Asset digital · {kind.title()}"
        trades.append(
            replace(
                trades[-1],
                trade_id=name,
                netting_set_id=name,
                product="digital_asset_option",
                option_type=kind,
                exercise_style=None,
                underlying=100.0,
            )
        )
    return Portfolio(
        FxSnapshot(date(2026, 12, 4), "USD", {"USD": 1.0}),
        tuple(trades),
        tuple(NettingTerms("Example", t.netting_set_id, False) for t in trades),
        notional_periods=tuple(periods),
        exercise_dates=tuple(dates),
    )


def instrument_source() -> LoadedPortfolio:
    return parse_portfolio(portfolio_files(instrument_portfolio()))


class InstrumentStudy:
    def __init__(self) -> None:
        self.exposures = ExposureStudy(instrument_source())
        self.portfolio = self.exposures.base.portfolio
        self.results = {r.terms.netting_set_id: r for r in self.exposures.base.results}

    def rows(self) -> list[Record]:
        rows = []
        for t in self.portfolio.trades:
            r = self.results[t.netting_set_id]
            schedule = self.portfolio.schedules.get(t.trade_id)
            components = r.exposure.trades
            rows.append(
                dict(
                    case=t.trade_id,
                    notional=schedule.average if schedule else t.notional,
                    start=t.start_years,
                    expiry=t.expiry_years,
                    end=t.end_years,
                    delta=components[0].supervisory_delta if len(components) == 1 else None,
                    effective=fsum(c.effective_notional for c in components),
                    addon=r.exposure.addon,
                    ead=r.ead,
                )
            )
        return rows

    def payoff_rows(self, kind: str) -> list[Record]:
        """Compare the continuous collar approximation with the discontinuous asset payoff."""
        parent = next(
            t
            for t in self.portfolio.trades
            if t.product == "digital_asset_option" and t.option_type == kind
        )
        vanilla, cash = asset_digital_legs(parent)
        collar = self.results[parent.netting_set_id].exposure.trades[1].digital
        sign = 1 if kind == "call" else -1
        low, high = collar.lower_strike, collar.upper_strike
        rows = []
        for i in range(161):
            price = parent.strike * (320 + i) / 400
            active = sign * (price - parent.strike) > 0
            option = (
                (1 if vanilla.direction == "buy" else -1)
                * vanilla.quantity
                * max(sign * (price - parent.strike), 0)
            )
            ramp = (price - low if sign == 1 else high - price) / (high - low)
            rows.append(
                dict(
                    price=price,
                    exact=parent.quantity * price if active else 0.0,
                    replicated=option + (cash.cash_payout if active else 0.0),
                    collar=option + cash.cash_payout * min(1.0, max(0.0, ramp)),
                )
            )
        return rows


def instrument_checks(study: InstrumentStudy, reference: Path | None = None) -> list[Record]:
    """Compare two independent price bumps with the production stages."""
    path = reference or files("saccr").joinpath("data", "instrument_reference.json")
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    require(
        snapshot["inputs"] == study.exposures.source.source_hashes, "stale instrument reference"
    )
    require(set(snapshot["cases"]) == set(study.results), "instrument reference coverage mismatch")
    checks = []
    for row in study.rows():
        coarse, fine = snapshot["cases"][row["case"]]
        stages = {"effective", "addon", "ead"}
        if row["notional"] is not None:
            stages.add("principal")
        if row["expiry"] is not None and row["delta"] is not None:
            stages.add("delta")
        require(coarse.keys() == fine.keys() == stages, "incomplete instrument stages")
        for field in sorted(stages):
            value = row["notional" if field == "principal" else field]
            gap = value - fine[field]
            drift = fine[field] - coarse[field]
            tolerance = 1e-8 if field == "delta" else 0.01
            checks.append(
                dict(
                    case=row["case"],
                    stage=field,
                    engine=value,
                    reference=fine[field],
                    difference=gap,
                    bump_change=drift,
                    tolerance=tolerance,
                    match=max(abs(gap), abs(drift)) <= tolerance,
                )
            )
    return checks
