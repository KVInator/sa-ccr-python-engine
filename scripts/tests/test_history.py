"""Cash, exposure and attribution identities independent of the stored summaries."""

import unittest
from datetime import date, timedelta
from io import BytesIO
from math import copysign

from openpyxl import load_workbook

from saccr.analytics.attribution import Attribution
from saccr.analytics.history import HistoricalStudy, rebase, window


class ReplayTests(unittest.TestCase):
    def test_cash_and_components(self):
        for w in HistoricalStudy().windows:
            balances = {}
            self.assertEqual(len(w["calls"]), 4 * len(w["daily"]))
            for i, r in enumerate(w["daily"]):
                rc = 0
                for c in w["calls"][4 * i : 4 * i + 4]:
                    self.assertEqual(c["date"], r["date"])
                    old = balances.get(c["book"], 0)
                    target = copysign(max(0, abs(c["mark"]) - 50000), c["mark"])
                    expected = old if abs(old - target) < 25000 else target
                    self.assertAlmostEqual(c["call"], expected - old)
                    self.assertAlmostEqual(c["balance"], expected)
                    balances[c["book"]] = expected
                    rc += max(75000, c["mark"] - expected)
                self.assertAlmostEqual(r["rc"], rc)
                self.assertAlmostEqual(sum(balances.values()), r["vm"])
                self.assertAlmostEqual(1.4 * (rc + r["pfe"]) + r["cap"], r["ead"])

    def test_endpoint_conservation(self):
        for w in HistoricalStudy().windows:
            s = w["summary"]
            self.assertAlmostEqual(
                s["opening"] + s["roll"] + s["market"] + s["margin"], w["daily"][-1]["ead"]
            )
            for k in ("sequential", "shapley"):
                self.assertAlmostEqual(sum(e[k] for e in w["effects"]), s["market"])

    def test_flat_replay(self):
        first = date(2024, 1, 1)
        row = (4, 4, 1, 4000, 70, 20, 1.2)
        panel = {first + timedelta(days=i): row for i in range(75) if i % 7 < 5}
        self.assertAlmostEqual(window(panel, first)["summary"]["market"], 0)
        with self.assertRaises(ValueError):
            window({}, first)
        with self.assertRaises(ValueError):
            rebase((4, 4, 1, 4000, -1, 20, 1.2), row)

    def test_export_settings(self):
        out = BytesIO()
        Attribution(4).write_audit(out)
        self.assertEqual(list(load_workbook(out)["Run"].values)[1][:2], (4, 13))
