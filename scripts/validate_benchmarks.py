"""Regression checks for the SA-CCR comparison portfolios."""

import unittest
from dataclasses import replace

from saccr import SaccrEngine
from saccr.collateral_study import CollateralCase, collateral_source


class RatesBoundaries(unittest.TestCase):
    def test_end_date_buckets(self):
        p = collateral_source(CollateralCase.CASH).portfolio
        for end, expected in ((0.999, "1"), (1, "2"), (1.001, "2"), (5, "2"), (5.001, "3")):
            with self.subTest(end=end):
                trade = replace(p.trades[0], end_years=end, maturity_years=end)
                (result,) = SaccrEngine().calculate(replace(p, trades=(trade,)))
                self.assertEqual(result.exposure.trades[0].risk.subset, expected)


if __name__ == "__main__":
    unittest.main()
