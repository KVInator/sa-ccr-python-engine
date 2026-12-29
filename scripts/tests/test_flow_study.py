"""Offline evidence, time ordering, model selection and independent EAD checks."""

import unittest
from math import fsum
from statistics import mean

from saccr.analytics.market import FlowStudy
from saccr.validation.flow_study import FlowValidation


class ValidationChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = FlowValidation()
        cls.data = cls.study.data

    def test_complete_archive_ledger(self):
        rows = self.data["archives"]
        self.assertEqual(len({(r["day"], r["asset"]) for r in rows}), 396)
        self.assertEqual(sum(r["records"] for r in rows), 8651858)
        self.assertEqual(
            sum(r["retained"] for r in rows), sum(r["count"] for r in self.data["daily"])
        )
        for r in rows:
            self.assertEqual(
                r["records"], sum(v for k, v in r.items() if k != "records" and isinstance(v, int))
            )

    def test_empty_credit_days(self):
        rows = self.data["daily"]
        self.assertEqual(len({(r["family"], r["day"]) for r in rows}), 4 * 132)
        empty = [r for r in rows if not r["count"]]
        self.assertEqual(len(empty), 4)
        self.assertTrue(
            all(r["median"] is None and r["family"] == "CFTC single-name CDS" for r in empty)
        )

    def test_frozen_replay(self):
        base = next(r for r in FlowStudy().rows if r["family"] == "FX forwards")
        (row,) = self.study.section("scores", "Replay", "Conditional")
        for field, prior in (
            ("median", "generated_usd"),
            ("observed", "observed_usd"),
            ("fit", "fit"),
            ("holdout", "holdout"),
        ):
            self.assertAlmostEqual(row[field], base[prior])

    def test_training_precedes_holdout(self):
        days = sorted({r["day"] for r in self.data["archives"]})
        targets = []
        for r in (
            self.study.section("scores", "Development", "Conditional")
            + self.study.section("scores", "Replay", "Conditional")
            + self.study.section("scores", "Retest", "Conditional")
        ):
            i = days.index(r["first"])
            self.assertEqual(r["start"], days[i - 20])
            self.assertEqual(r["through"], days[i - 1])
            targets.extend(days[i : days.index(r["last"]) + 1])
        self.assertEqual(targets, days[20:])

    def test_development_only_ranking(self):
        scores = {}
        for item in self.data["ranking"]:
            key = item["model"]
            rows = self.study.section("scores", "Development", key)
            self.assertEqual(len(rows), 20)
            self.assertLess(max(r["last"] for r in rows), "2026-11-30")
            scores[key] = mean(r["wasserstein"] for r in rows)
            self.assertAlmostEqual(scores[key], item["mean"])
        self.assertEqual(min(scores, key=scores.get), self.study.selected)

    def test_exposure_from_signed_ranks(self):
        for r in self.study.exposures:
            rows = self.study.section("quantiles", r["period"], r["series"])
            self.assertEqual(len(rows), 100)
            values = [q["usd"] for q in rows]
            self.assertEqual(values, sorted(values))
            nets = [
                fsum((-v if i in (1, 4, 7) else v) for i, v in enumerate(values[j::10]))
                for j in range(10)
            ]
            self.assertAlmostEqual(r["ead"], 1.4 * 0.04 * fsum(map(abs, nets)), delta=0.00001)

    def test_fail_retest(self):
        for period, expected in [("Replay", True), ("Retest", False)]:
            rows = {r["model"]: r for r in self.study.comparison(period, self.study.selected)}
            for field in ("ead_gap", "wasserstein"):
                self.assertEqual(
                    abs(rows[self.study.selected][field]) < abs(rows["Conditional"][field]),
                    expected,
                )

    def test_distribution_mass(self):
        for period in ("Replay", "Retest"):
            for name in ["Observed", *self.study.models]:
                rows = self.study.section("distributions", period, name)
                self.assertAlmostEqual(fsum(r["share"] for r in rows), 1.0)
                self.assertEqual(rows[-1]["cdf"], 1.0)
                self.assertEqual(sorted(r["cdf"] for r in rows), [r["cdf"] for r in rows])

    def test_extreme_exclusion_bounds(self):
        fit, holdout = [r for r in self.data["sensitivity"] if r["scope"] == "Capped + invalid"]
        self.assertGreater(fit["low"], holdout["high"])


class DiagnosticChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from importlib.util import find_spec

        if any(find_spec(name) is None for name in ("scipy", "numpy", "pandas", "pyarrow")):
            raise unittest.SkipTest("Install the research extra to check fitting kernels")

    def test_translation_distance(self):
        import numpy as np

        from research.flow_diagnostics import distance

        x = np.array([1.0, 2.0, 3.0, 4.0])
        d = distance(x, 10 * x, np.array([5.0]))
        self.assertAlmostEqual(d["ks"], 1.0)
        self.assertAlmostEqual(d["wasserstein"], np.log(10.0))
        self.assertAlmostEqual(d["psi"], 1.6 * np.log(9.0))
        self.assertAlmostEqual(distance(x, x, np.array([2.0]))["psi"], 0.0)

    def test_weights_ignore_unseen_groups(self):
        import pandas as pd

        from research.flow_diagnostics import composition

        train = pd.DataFrame(dict(code=list("AABB"), usd=[1.0, 2.0, 9.0, 10.0]))
        target = pd.DataFrame(dict(code=list("ABBBC"), usd=[1, 2, 3, 4, 5]))
        row = composition(train, target, "code")
        self.assertEqual(row["covered"], 4)
        self.assertEqual(row["reweighted"], 9)
        with self.assertRaises(ValueError):
            composition(train, target, "code", 3)

    def test_day_resampling_and_bounds(self):
        import pandas as pd

        from research.flow_diagnostics import bootstrap, bounds

        train = pd.DataFrame(dict(day=[1, 1, 2], usd=[1.0, 1.0, 1.0]))
        self.assertEqual(bootstrap(train, train.assign(usd=2.0), 10), [1.0, 1.0])
        self.assertEqual(bounds([1.0, 2.0, 3.0], 1), [1.5, 2.5])


if __name__ == "__main__":
    unittest.main()
