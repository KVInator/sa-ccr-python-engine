"""Independent checks of contractual timing, notional weighting and digital replication."""

import unittest
from dataclasses import replace
from io import BytesIO
from math import exp, log
from statistics import NormalDist

from openpyxl import load_workbook

from saccr import InputError, SaccrEngine
from saccr.analytics.instruments import InstrumentStudy, instrument_checks
from saccr.collateral.agreements import AgreementBook, AgreementEngine, Membership
from saccr.core.domain import ExerciseDate, Margin, NotionalPeriod, Portfolio
from saccr.core.trades import asset_digital_legs
from saccr.reporting.io import parse_portfolio, portfolio_files


class InstrumentChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = InstrumentStudy()
        cls.book = cls.study.portfolio
        cls.trades = {t.trade_id: t for t in cls.book.trades}

    def single(self, name):
        t = self.trades[name]
        return Portfolio(
            self.book.fx,
            (t,),
            tuple(n for n in self.book.netting_sets if n.netting_set_id == name),
            notional_periods=tuple(p for p in self.book.notional_periods if p.trade_id == name),
            exercise_dates=tuple(d for d in self.book.exercise_dates if d.trade_id == name),
        )

    def test_numerical_reference(self):
        rows = instrument_checks(self.study)
        self.assertEqual(len(rows), 61)
        self.assertEqual([r for r in rows if not r["match"]], [])

    def test_weights(self):
        for product, factor in (("Swap", 0.005), ("CDS", 0.0054)):
            for profile, amount in (("Level", 8e6), ("Amortising", 7.2e6), ("Accreting", 8.8e6)):
                name = f"{product} · {profile}"
                result = self.study.results[name]
                self.assertAlmostEqual(
                    result.ead, 1.4 * amount * (1 - exp(-0.25)) / 0.05 * factor, places=7
                )
                p = self.single(name)
                flat = replace(
                    p, trades=(replace(p.trades[0], notional=amount),), notional_periods=()
                )
                self.assertEqual(SaccrEngine().calculate(flat), SaccrEngine().calculate(p))

    def test_foreign_basis_and_index_schedules(self):
        for name, fields, factor in (
            (
                "Swap · Amortising",
                dict(
                    product="basis_swap",
                    basis_first="A",
                    basis_second="B",
                    direction="receive_first",
                ),
                0.0025,
            ),
            ("CDS · Amortising", dict(product="cds_index", credit_grade="IG"), 0.0038),
        ):
            p = self.single(name)
            fx = replace(p.fx, rates={"EUR": 1.2, "USD": 1.0})
            t = replace(p.trades[0], currency="EUR", **fields)
            (r,) = SaccrEngine().calculate(replace(p, fx=fx, trades=(t,)))
            self.assertAlmostEqual(
                r.ead, 7.2e6 * 1.2 * (1 - exp(-0.25)) / 0.05 * factor * 1.4, places=7
            )

    def test_spot_styles_across_classes(self):
        for style in ("Asian", "American", "Bermudan"):
            p = self.single("Equity · " + style)
            fx = replace(p.fx, rates={"EUR": 1.2, "USD": 1.0})
            for fields, vol in (
                (dict(product="equity_index_option"), 0.75),
                (dict(product="commodity_option", commodity_group="metals"), 0.7),
                (
                    dict(
                        product="fx_option",
                        currency="EUR",
                        currency_2="USD",
                        notional=1e6,
                        notional_2=1.2e6,
                        quantity=None,
                        unit_price=None,
                        reference=None,
                    ),
                    0.15,
                ),
            ):
                t = replace(p.trades[0], **fields)
                (r,) = SaccrEngine().calculate(replace(p, fx=fx, trades=(t,)))
                expected = NormalDist().cdf(log(t.underlying / t.strike) / vol + vol / 2)
                self.assertAlmostEqual(r.exposure.trades[0].supervisory_delta, expected, places=12)

    def test_forward_start_and_order(self):
        p = self.single("Swap · Level")
        t = replace(p.trades[0], start_years=1.0)
        intervals = (NotionalPeriod(t.trade_id, 2, 5, 4e6), NotionalPeriod(t.trade_id, 1, 2, 12e6))
        q = replace(p, trades=(t,), notional_periods=intervals)
        self.assertEqual(q.schedules[t.trade_id].average, 6e6)
        self.assertEqual(
            SaccrEngine().calculate(q),
            SaccrEngine().calculate(replace(q, notional_periods=intervals[::-1])),
        )

    def test_schedule_errors(self):
        p = self.single("CDS · Level")
        a, b, c = p.notional_periods
        for periods in (
            (),
            (a, c),
            (a, a, b, c),
            (b, c),
            (a, b),
            (a, replace(b, trade_id="missing"), c),
        ):
            with self.assertRaises(InputError):
                replace(p, notional_periods=periods)
        with self.assertRaises(InputError):
            replace(p, trades=(replace(p.trades[0], notional=1.0),))
        with self.assertRaises(InputError):
            replace(a, notional=-1.0)

    def test_swaption_dates(self):
        p = self.single("Swaption · Bermudan")
        t = p.trades[0]
        for settlement, maturity in (("cash", 4.0), ("physical", 6.0)):
            q = replace(p, trades=(replace(t, settlement=settlement, maturity_years=maturity),))
            r = SaccrEngine().calculate(q)[0].exposure
            self.assertEqual(len(r.trades), 1)
            expected = 8e6 * (exp(-0.05) - exp(-0.30)) / 0.05 * NormalDist().cdf(0.5)
            self.assertAlmostEqual(r.trades[0].effective_notional, expected, places=7)
        for dates in (
            (),
            p.exercise_dates[1:],
            p.exercise_dates[:-1],
            p.exercise_dates * 2,
            (*p.exercise_dates, ExerciseDate("unknown", 1)),
        ):
            with self.assertRaises(InputError):
                replace(p, exercise_dates=dates)

    def test_option_styles(self):
        for style, price in (
            ("Asian", 90),
            ("American", 100),
            ("European", 100),
            ("Bermudan", 100),
        ):
            r = self.study.results[f"Equity · {style}"]
            delta = NormalDist().cdf(log(price / 100) / 1.2 + 0.6)
            self.assertAlmostEqual(r.ead, 1.4 * 0.32 * 1e6 * delta, places=7)
        with self.assertRaises(InputError):
            replace(self.trades["Swap · Level"], exercise_style="american")

    def test_asset_payoffs_and_signs(self):
        for kind in ("call", "put"):
            p = self.single(f"Asset digital · {kind.title()}")
            for side, sign in (("buy", 1), ("sell", -1)):
                t = replace(p.trades[0], direction=side, market_value=1234.0)
                vanilla, cash = asset_digital_legs(t)
                for price in (50.0, 95.0, 99.99, 100.0, 100.01, 105.0, 160.0):
                    move = (price - 100) * (1 if kind == "call" else -1)
                    payoff = (
                        (1 if vanilla.direction == "buy" else -1) * vanilla.quantity * max(move, 0)
                    )
                    payoff += (1 if cash.direction == "buy" else -1) * cash.cash_payout * (move > 0)
                    self.assertAlmostEqual(payoff, sign * 10000 * price * (move > 0))
                r = SaccrEngine().calculate(replace(p, trades=(t,)))[0].exposure
                self.assertEqual(r.market_value, 1234)
                self.assertEqual(len(r.trades), 2)
                self.assertEqual(r.trades[0].supervisory_delta > 0, side == "buy")
                self.assertEqual(
                    r.trades[1].supervisory_delta > 0, (side == "buy") == (kind == "call")
                )
            for point in self.study.payoff_rows(kind):
                if abs(point["price"] - 100) >= 5:
                    self.assertAlmostEqual(point["exact"], point["collar"])
                elif point["price"] == 100:
                    self.assertEqual(point["collar"], 500000.0)

    def test_cash_leg_cap(self):
        p = self.single("Asset digital · Call")
        t = replace(p.trades[0], expiry_years=0.0001, maturity_years=0.0001)
        terms = replace(p.netting_sets[0], margin=Margin.TWO_WAY, estimated_mpor_days=40)
        q = replace(p, trades=(t,), netting_sets=(terms,))
        r = SaccrEngine().calculate(q)[0]
        self.assertEqual(r.exposure.trades[1].effective_notional, 1e6 / 0.32)
        self.assertLess(r.unmargined.trades[1].effective_notional, 1e6 / 0.32)

    def test_hierarchy(self):
        for name in ("Asset digital · Put", "Swaption · Bermudan", "CDS · Amortising"):
            p = self.single(name)
            book = AgreementBook(p, (), (Membership(name),))
            (r,) = AgreementEngine().evaluate(book)
            self.assertAlmostEqual(r.ead, self.study.results[name].ead)

    def test_round_trip(self):
        source = parse_portfolio(portfolio_files(self.book))
        self.assertEqual(source.portfolio, self.book)
        data = BytesIO()
        self.study.exposures.write_audit(data, self.study.exposures.base)
        x = load_workbook(data)
        self.assertEqual(x["Exercise Dates"].max_row, 9)
        self.assertEqual(x["Notional Schedule"].max_row, 19)
        self.assertEqual(x["Trades"].max_row, 16)
        self.assertEqual(x["Trade Exposures"].max_row, 18)
        meta = dict(x["Run"].values)
        for key, value in source.source_hashes.items():
            self.assertEqual(meta["sha256 " + key], value)


if __name__ == "__main__":
    unittest.main()
