"""Closed-form controls with inputs independent of the regulatory parameter tables."""

import unittest
from dataclasses import replace
from math import exp, sqrt
from statistics import NormalDist

from saccr import SaccrEngine
from saccr.analytics.instruments import InstrumentStudy
from saccr.analytics.valuation import option
from saccr.core.domain import Margin
from saccr.core.rules import maturity_factor, supervisory_duration


class IndependentControls(unittest.TestCase):
    def test_margined_equity_options(self):
        book = InstrumentStudy().portfolio
        trade = next(t for t in book.trades if t.trade_id == "Equity · European")
        terms = next(n for n in book.netting_sets if n.netting_set_id == trade.trade_id)
        for days in (10, 20, 40):
            for payoff, sign in (("call", 1), ("put", -1)):
                with self.subTest(days=days, payoff=payoff):
                    case = replace(
                        book,
                        trades=(replace(trade, option_type=payoff),),
                        netting_sets=(
                            replace(terms, margin=Margin.TWO_WAY, estimated_mpor_days=days),
                        ),
                        exercise_dates=(),
                        notional_periods=(),
                    )
                    (result,) = SaccrEngine().calculate(case)
                    delta = NormalDist().cdf(sign * 0.6)
                    expected = 1.4 * 1e6 * delta * 0.32 * 1.5 * sqrt(days / 250)
                    self.assertAlmostEqual(result.ead, expected, places=6)

    def test_six_month_factors(self):
        self.assertAlmostEqual(supervisory_duration(0, 0.5), (1 - exp(-0.025)) / 0.05)
        self.assertAlmostEqual(maturity_factor(0.5, None), sqrt(0.5))

    def test_pricing_parity(self):
        for normal in (False, True):
            for f in (0.01, 0.04, 0.07):
                for sd in (0, 0.01, 0.2):
                    self.assertAlmostEqual(
                        option(f, 0.04, sd, 1, normal) - option(f, 0.04, sd, -1, normal), f - 0.04
                    )
