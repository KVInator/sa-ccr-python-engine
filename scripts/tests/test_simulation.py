"""Matched contracts, independent pricing and daily margin timing."""

import unittest
from importlib.util import find_spec
from math import exp

if find_spec("numpy"):
    import numpy as np

    from saccr.analytics.monte_carlo import Simulation
    from saccr.analytics.simulation import (
        MEAN_REVERSION,
        RATE,
        benchmark,
        bond,
        marks,
        paths,
        settle,
    )


@unittest.skipUnless(find_spec("numpy"), "simulation requires NumPy")
class ExposureSimulationTests(unittest.TestCase):
    def test_inception(self):
        np.testing.assert_allclose(marks((0, 1, 1, 0.012), 0, 0.01), 0, atol=1e-7)
        self.assertEqual(benchmark("Gross"), benchmark("Netted"))
        self.assertEqual(benchmark("Daily VM")["rc"], 75000)
        self.assertEqual(benchmark("Daily VM"), benchmark("10d gap"))

    @unittest.skipUnless(find_spec("QuantLib"), "research extra required")
    def test_quantlib_hull_white(self):
        import QuantLib as ql

        sigma = 0.009
        curve = ql.YieldTermStructureHandle(
            ql.FlatForward(ql.Date(2, 1, 2026), RATE, ql.Actual365Fixed())
        )
        hw = ql.HullWhite(curve, MEAN_REVERSION, sigma)
        for t in (0.1, 0.5, 1):
            shift = 0.5 * (sigma * (1 - exp(-MEAN_REVERSION * t)) / MEAN_REVERSION) ** 2
            for x in (-0.02, 0, 0.03):
                for end in (2, 3):
                    self.assertAlmostEqual(
                        bond(x, t, end, sigma), hw.discountBond(t, end, RATE + x + shift), places=8
                    )

    def test_cash_timing(self):
        ledger = [np.zeros(128)]
        for day, (gross, net, vm, gap), trades in paths(128, 4):
            value = sum(trades)
            self.assertTrue(np.all(net <= gross + 1e-7))
            np.testing.assert_allclose(gap, np.maximum(value - ledger[max(0, day - 10)], 0))
            prior = ledger[-1]
            target = value - np.clip(value, -50000, 50000)
            ledger.append(np.where(abs(target - prior) < 25000, prior, target))
            np.testing.assert_allclose(vm, np.maximum(value - ledger[-1], 0))
            self.assertLessEqual(float(vm.max()), 75000.000001)
        np.testing.assert_equal(settle(np.array([-75000, 74999, 75000]), 0), [-25000, 0, 25000])

    def test_reference_and_effective_profile(self):
        for independent in (True, False):
            s = Simulation(4096, 150, independent)
            self.assertLess(abs(s.validation[0]["z"]), 4)
            for r in s.summary:
                self.assertGreaterEqual(r["effective_epe"] + 1e-7, r["epe"])
                self.assertGreaterEqual(r["p99"], r["p95"])
            self.assertTrue(all(b["usd"] > 0 for b in s.benefits))
        with self.assertRaises(ValueError):
            Simulation(0)

    def test_equity_reference_grid(self):
        from saccr.analytics.market import snapshot
        from saccr.analytics.monte_carlo import equity_reference

        fit = snapshot("exposure_fit.json")
        fine = equity_reference(fit, steps=1000)
        daily = equity_reference(fit)
        weekly = equity_reference(fit, steps=50)
        self.assertLess(abs(daily - fine), 0.01)
        self.assertLess(abs(daily - fine), abs(weekly - fine))
        self.assertEqual(equity_reference(fit, True), equity_reference(fit, True, steps=50))
