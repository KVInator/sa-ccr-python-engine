"""Reconcile the public flow split, generated samples and matched valuation experiment."""

import unittest
from copy import deepcopy
from dataclasses import replace

from saccr.analytics.market import FlowStudy, simulate
from saccr.analytics.marks import MarkStudy, apply_marks
from saccr.core.domain import InputError


class MarketChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flow = FlowStudy()
        cls.pricing = MarkStudy()

    def test_archives(self):
        rows = self.flow.data["reports"]
        self.assertEqual(len({r["file"] for r in rows}), 180)
        self.assertEqual(sum(r["records"] for r in rows), 29300528)
        for row in rows:
            self.assertEqual(row["records"], row["retained"] + sum(row["excluded"].values()))

    def test_split(self):
        data = self.flow.data
        for key in ("fit", "holdout"):
            sources = [r for r in data["reports"] if (r["day"] < "2026-11-30") == (key == "fit")]
            self.assertEqual(len(sources), 120 if key == "fit" else 60)
            self.assertEqual(
                sum(r["retained"] for r in sources), sum(r[key] for r in self.flow.rows)
            )
            for family in data[key].values():
                if key == "fit":
                    self.assertEqual(family["count"], sum(c["n"] for c in family["cells"]))
                else:
                    self.assertNotIn("cells", family)

    def test_marginals(self):
        for row in self.flow.rows:
            for dim in ("tenor", "currency"):
                cells = [
                    r
                    for r in self.flow.coverage
                    if r["family"] == row["family"] and r["dimension"] == dim
                ]
                for window in ("fit", "holdout", "generated"):
                    self.assertEqual(sum(c[window] for c in cells), row[window])
                overlap = sum(min(r["holdout_share"], r["generated_share"]) for r in cells)
                self.assertAlmostEqual(1 - overlap, row[dim + "_tv"])

    def test_replay(self):
        sample = self.flow.data["fit"]["fx"]

        def draw(seed):
            return list(simulate(sample, seed, 100))

        self.assertEqual(draw(4), draw(4))
        self.assertNotEqual(draw(4), draw(5))
        self.assertTrue(all(y > 0 and a > 0 for _, y, a in draw(4)))

    def test_mark_integrity(self):
        for edit in (
            "duplicate",
            "missing",
            "unknown",
            "nonfinite",
            "currency",
            "as_of",
            "contracts",
        ):
            with self.subTest(edit=edit), self.assertRaises(InputError):
                scenario = deepcopy(self.pricing.source["scenarios"][0])
                rows = scenario["marks"]
                if edit == "duplicate":
                    rows.append(rows[0])
                elif edit == "missing":
                    rows.pop()
                elif edit == "unknown":
                    rows[0]["trade_id"] = "unmatched"
                elif edit == "nonfinite":
                    rows[0]["npv"] = float("nan")
                else:
                    scenario[edit] = "wrong"
                apply_marks(self.pricing.book, scenario)

    def test_marks_only(self):
        original = self.pricing.book
        for scenario in self.pricing.source["scenarios"]:
            book = apply_marks(original, scenario)
            self.assertEqual(
                replace(book, trades=tuple(replace(t, market_value=0.0) for t in book.trades)),
                original,
            )
            for row in scenario["marks"]:
                self.assertAlmostEqual(row["npv"], row["discount_check"], delta=1e-5)

    def test_exposure(self):
        rows = self.pricing.rows
        self.assertEqual(len({r["addon"] for r in rows}), 1)
        for row, expected in zip(rows, [627398.02, 908507.21, 5394486.07], strict=True):
            self.assertEqual(row["caps"], 0)
            self.assertAlmostEqual(row["ead"], 1.4 * (row["rc"] + row["pfe"]))
            self.assertAlmostEqual(row["ead"], expected, places=2)


if __name__ == "__main__":
    unittest.main()
