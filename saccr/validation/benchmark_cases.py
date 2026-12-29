"""Fixed CRE99 and synthetic portfolios for paired implementation runs."""

from dataclasses import dataclass, replace
from datetime import date
from hashlib import sha256

from saccr.core.domain import FxSnapshot, Margin, NettingTerms, Portfolio, Trade
from saccr.reporting.io import portfolio_files

# CRE99 notionals already express USD equivalents. Retain the hedge currency.
FX = FxSnapshot(date(2023, 1, 1), "USD", {"USD": 1.0, "EUR": 1.0})
UNMARGINED = NettingTerms("CP", "NS", True)
MPORS = (10, 14, 20, 40)
CASH = (-50000, 0, 80000, 120000, 250000)


@dataclass(frozen=True)
class BenchmarkCase:
    name: str
    family: str
    portfolio: Portfolio
    # Published USD thousands, ordered as RC, aggregate add-on and EAD.
    published: tuple[int, int, int] | None = None

    @property
    def digest(self) -> str:
        h = sha256()
        for name, content in sorted(portfolio_files(self.portfolio).items()):
            h.update(name.encode() + b"\0" + sha256(content).digest())
        return h.hexdigest()


def _swap(name: str, end: float, mark: float, pay: bool = True) -> Trade:
    return Trade(
        name,
        "CP",
        "NS",
        "irs",
        "pay_fixed" if pay else "receive_fixed",
        mark,
        end,
        "USD",
        notional=10e6,
        start_years=0.0,
        end_years=end,
    )


def cre99_cases() -> tuple[BenchmarkCase, ...]:
    rates = (
        _swap("R1", 10, 30000),
        _swap("R2", 4, -20000, False),
        Trade(
            "R3",
            "CP",
            "NS",
            "swaption",
            "buy",
            50000,
            11,
            "EUR",
            notional=5e6,
            start_years=1,
            end_years=11,
            expiry_years=1,
            underlying=0.06,
            strike=0.05,
            option_type="put",
            settlement="physical",
        ),
    )
    credit = tuple(
        Trade(
            key,
            "CP",
            "NS",
            product,
            side,
            mark,
            end,
            ccy,
            notional=10e6,
            start_years=0,
            end_years=end,
            reference=ref,
            credit_grade=grade,
        )
        for key, product, side, mark, end, ccy, ref, grade in (
            ("C1", "cds", "buy_protection", 20000, 3, "USD", "A", "AA"),
            ("C2", "cds", "sell_protection", -40000, 6, "EUR", "B", "BBB"),
            ("C3", "cds_index", "buy_protection", 0, 5, "USD", "CDX.IG", "IG"),
        )
    )
    commodities = tuple(
        Trade(
            key,
            "CP",
            "NS",
            "commodity_forward",
            side,
            mark,
            end,
            "USD",
            quantity=amount,
            unit_price=1.0,
            commodity_group=group,
            reference=ref,
        )
        for key, side, mark, end, amount, group, ref in (
            ("WTI", "long", -50000, 0.75, 10e6, "energy", "Oil/Gas"),
            ("Brent", "short", -30000, 2, 20e6, "energy", "Oil/Gas"),
            ("Silver", "long", 100000, 5, 10e6, "metals", "Silver"),
        )
    )
    weekly = replace(
        UNMARGINED,
        margin=Margin.TWO_WAY,
        vm=50000,
        nica=150000,
        minimum_transfer=5000,
        remargin_days=5,
    )
    return tuple(
        BenchmarkCase(name, "CRE99", Portfolio(FX, trades, (terms,)), published)
        for name, trades, terms, published in (
            ("1 · Rates", rates, UNMARGINED, (60, 347, 569)),
            ("2 · Credit", credit, UNMARGINED, (0, 282, 381)),
            ("3 · Commodities", commodities, UNMARGINED, (20, 3841, 5406)),
            ("4 · Rates + credit", rates + credit, UNMARGINED, (40, 629, 936)),
            ("5 · Weekly margin", rates + commodities, weekly, (0, 1401, 1879)),
        )
    )


def benchmark_cases() -> tuple[BenchmarkCase, ...]:
    cases = list(cre99_cases())
    for pay in (False, True):
        trades = (_swap("Long", 7, 120000), _swap("Short", 2, -40000, pay))
        for days in MPORS:
            for cash in CASH:
                terms = replace(UNMARGINED, margin=Margin.TWO_WAY, vm=cash, remargin_days=days - 9)
                side = "Parallel" if pay else "Offset"
                cases.append(
                    BenchmarkCase(
                        f"{side} / {days}d / {cash:+,}", "Sweep", Portfolio(FX, trades, (terms,))
                    )
                )
    for end, other in ((1, 4), (0.5, None), (0.5, 4), (0.5, 7)):
        trades = (_swap("Front", end, 0),)
        if other:
            trades += (_swap("Back", other, 0, False),)
        label = f"{end}y" + (f" vs {other}y" if other else " alone")
        cases.append(BenchmarkCase(label, "Boundary", Portfolio(FX, trades, (UNMARGINED,))))
    return tuple(cases)
