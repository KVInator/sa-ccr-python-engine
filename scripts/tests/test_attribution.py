"""Matched reference marks, margin timing and exposure conservation."""

import unittest
from importlib.util import find_spec

from saccr.analytics.attribution import Attribution, replay


class AttributionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = Attribution()

    @unittest.skipUnless(find_spec("scipy"), "install research extra for numerical quadrature")
    def test_independent_prices(self):
        from research.verify_marks import reference

        for close, stage in enumerate(("Opening", "Margin replay")):
            expected = reference(bool(close))
            observed = {r["trade"]: r["usd"] for r in self.study.marks if r["stage"] == stage}
            self.assertEqual(expected.keys(), observed.keys())
            for name, value in expected.items():
                self.assertAlmostEqual(value, observed[name], delta=0.005, msg=name)

    def test_reconciliation(self):
        b = self.study.bridge
        for row in b:
            sets = [r for r in self.study.sets if r["stage"] == row["stage"]]
            self.assertAlmostEqual(
                sum(1.4 * (r["rc"] + r["pfe"]) + r["cap"] for r in sets), row["ead"], places=6
            )
        for method in ("sequential", "shapley"):
            self.assertAlmostEqual(
                sum(r[method] for r in self.study.effects), b[-2]["ead"] - b[4]["ead"], places=6
            )
        self.assertAlmostEqual(b[-1]["ead"], 4576951.08, places=2)

    def test_call_dates(self):
        _, rows = replay(2)
        self.assertTrue(
            all(not r["call"] for r in rows if r["date"] in ("2026-12-08", "2026-12-10"))
        )
        self.assertTrue(all(not r["call"] or abs(r["call"]) >= 25000 for r in rows))
        with self.assertRaises(ValueError):
            replay(0)
