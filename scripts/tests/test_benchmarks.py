"""Regression checks for the SA-CCR comparison portfolios."""

import json
import unittest
from dataclasses import replace
from importlib.resources import files
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from openpyxl import load_workbook

from saccr import SaccrEngine
from saccr.analytics.collateral_study import CollateralCase, collateral_source
from saccr.core.domain import InputError, PremiumPayment
from saccr.validation.benchmark import BenchmarkStudy
from saccr.validation.benchmark_cases import cre99_cases


class RatesBoundaries(unittest.TestCase):
    def test_end_date_buckets(self):
        p = collateral_source(CollateralCase.CASH).portfolio
        for end, expected in ((0.999, "1"), (1, "2"), (1.001, "2"), (5, "2"), (5.001, "3")):
            with self.subTest(end=end):
                trade = replace(p.trades[0], end_years=end, maturity_years=end)
                (result,) = SaccrEngine().calculate(replace(p, trades=(trade,)))
                self.assertEqual(result.exposure.trades[0].risk.subset, expected)


class ImplementationChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.study = BenchmarkStudy()

    def test_cre99(self):
        self.assertEqual(len(self.study.published), 15)
        self.assertEqual([r for r in self.study.published if not r["match"]], [])
        self.assertEqual(self.study.family("CRE99")[-1]["days"], 14)
        self.assertEqual(
            [
                r["engine"]
                for r in self.study.stages
                if r["case"].startswith("2 ·") and r["stage"].endswith(".delta")
            ],
            [1, -1, 1],
        )

    def test_exact_exception_set(self):
        exceptions = {(r["case"], r["stage"]) for r in self.study.stages if not r["match"]}
        self.assertEqual(
            exceptions,
            {
                (name, stage)
                for name in ("0.5y alone", "0.5y vs 4y", "0.5y vs 7y")
                for stage in ("Front.adjusted", "Front.effective", "addon", "pfe", "ead")
            },
        )
        self.assertEqual(len(self.study.stages), 726)
        self.assertFalse(any(r["cap_binding"] for r in self.study.summary))

    def test_duration_and_correlation(self):
        from math import exp, sqrt

        short = 10e6 * (1 - exp(-0.025)) / 0.05 * sqrt(0.5)
        for row, (end, rho) in zip(self.study.bridges, ((0, 0), (4, 0.7), (7, 0.3)), strict=True):
            other = 10e6 * (1 - exp(-0.05 * end)) / 0.05
            # Orthogonal decomposition instead of the engine's quadratic expansion.
            ead = 1.4 * 0.005 * sqrt((short - rho * other) ** 2 + (1 - rho**2) * other**2)
            self.assertAlmostEqual(row["engine"], ead, places=7)
            self.assertAlmostEqual(
                row["duration"] + row["aggregation"], row["difference"], places=7
            )

    def test_stress_ordering(self):
        rows = self.study.family("Sweep")
        grid = {(r["direction"], r["days"], r["collateral"]): r["engine"] for r in rows}
        self.assertEqual(len(grid), 40)
        for (side, days, cash), ead in grid.items():
            if side == "Parallel":
                self.assertGreater(ead, grid["Offset", days, cash])
            for (other, d, c), value in grid.items():
                if other == side and ((d > days and c == cash) or (d == days and c < cash)):
                    self.assertGreater(value, ead)

    def test_reject_stale_snapshot(self):
        data = json.loads(
            files("saccr").joinpath("data", "reference.json").read_text(encoding="utf-8")
        )
        next(iter(data["cases"].values()))["sha256"] = "old"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "stale.json"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(InputError, "stale"):
                BenchmarkStudy(path)

    def test_audit(self):
        data = BytesIO()
        self.study.write_audit(data)
        book = load_workbook(data)
        self.assertEqual(book["Stages"].max_row, 727)
        for row, case in zip(list(book["Cases"].values)[1:], self.study.cases, strict=True):
            self.assertEqual(row[-1], case.digest)

    def test_premium_elections(self):
        rates, credit = cre99_cases()[:2]
        for case, index, election in (
            (rates, 2, "sold_option_zero"),
            (credit, 1, "protection_seller_cap"),
        ):
            p = case.portfolio
            trade = replace(p.trades[index], premium_treatment=election)
            paid = PremiumPayment(trade.trade_id, 3000, True)
            payments = (paid,)
            if index == 2:
                trade = replace(trade, direction="sell", remaining_payment_obligation=False)
            else:
                payments += (PremiumPayment(trade.trade_id, 1200, False),)
            p = replace(
                p,
                trades=(trade,),
                netting_sets=(replace(p.netting_sets[0], enforceable_netting=False),),
                premium_payments=payments,
            )
            (result,) = SaccrEngine().calculate(p)
            self.assertEqual(result.binding_cap, election)
            self.assertEqual(result.ead, 0 if index == 2 else 1200)
            with self.assertRaises(InputError):
                SaccrEngine().calculate(replace(p, netting_sets=case.portfolio.netting_sets))


if __name__ == "__main__":
    unittest.main()
