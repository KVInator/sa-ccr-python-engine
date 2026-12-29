"""Independent numerical and input checks for the collateral release."""

from dataclasses import replace
from decimal import Decimal as D
from hashlib import sha256
from io import BytesIO
from unittest import TestCase, main

from openpyxl import load_workbook

from saccr.analytics.collateral_study import CollateralCase, CollateralStudy, collateral_source
from saccr.analytics.demo import demo_source
from saccr.analytics.scenarios import ExposureStudy, MarginShocks, Scenario
from saccr.core.domain import CollateralPosition, InputError, Margin
from saccr.core.engine import SaccrEngine
from saccr.reporting.io import parse_portfolio, portfolio_files


class CollateralChecks(TestCase):
    def test_matched_case_against_hand_calculation(self) -> None:
        duration = (1 - D("-0.05").exp()) / D("0.05")
        addon = D(10_000_000) * duration * D("0.005")
        pfe = addon * D("0.3")
        comparison = CollateralStudy()
        figures = (
            (CollateralCase.CASH, D("0")),
            (CollateralCase.BOND, D("0.02")),
            (CollateralCase.FX_BOND, D("0.10")),
        )
        for case, rate in figures:
            with self.subTest(case=case):
                (actual,) = comparison.cases[case].base.results
                collateral = D(1_000_000) * (1 - rate)
                rc = D(1_100_000) - collateral
                self.assertAlmostEqual(actual.exposure.collateral, float(collateral), places=8)
                self.assertAlmostEqual(actual.exposure.replacement_cost, float(rc), places=8)
                self.assertAlmostEqual(actual.exposure.pfe, float(pfe), places=8)
                self.assertAlmostEqual(actual.ead, float(D("1.4") * (rc + pfe)), places=8)
                # Unmargined: N_R=250, T_M=10 and a one-year maturity factor of 1.
                unmargined_collateral = D(1_000_000) * (1 - rate * D("25.9").sqrt())
                unmargined_rc = D(1_100_000) - unmargined_collateral
                self.assertAlmostEqual(
                    actual.unmargined.collateral, float(unmargined_collateral), places=8
                )
                self.assertAlmostEqual(
                    actual.unmargined.ead, float(D("1.4") * (unmargined_rc + addon)), places=8
                )

    def test_regulatory_haircut_boundaries(self) -> None:
        portfolio = collateral_source(CollateralCase.BOND).portfolio
        (bond,) = portfolio.collateral
        for grade, maturity, expected in (
            ("AA-", 1, 0.005),
            ("AAA", 3, 0.02),
            ("AAA", 5, 0.04),
            ("AA", 10, 0.04),
            ("AAA", 10.01, 0.12),
            ("BBB-", 1, 0.01),
            ("A+", 3, 0.03),
            ("A", 10, 0.06),
            ("BBB", 11, 0.20),
            ("BB-", 2, 0.15),
        ):
            with self.subTest(grade=grade, maturity=maturity):
                item = replace(bond, rating=grade, residual_maturity_years=maturity)
                row = SaccrEngine().calculate(replace(portfolio, collateral=(item,)))[0]
                self.assertEqual(row.exposure.collateral_value.items[0].applied_haircut, expected)
        large_fx_bond = replace(bond, rating="BBB", residual_maturity_years=11, currency="EUR")
        row = SaccrEngine().calculate(replace(portfolio, collateral=(large_fx_bond,)))[0]
        self.assertEqual(row.unmargined.collateral, 0)
        self.assertEqual(row.unmargined.collateral_value.items[0].applied_haircut, 1)

    def test_mpor_and_received_vm_are_independent(self) -> None:
        source = collateral_source(CollateralCase.FX_BOND)
        study = ExposureStudy(source, MarginShocks(10, 0))
        base, mpor, vm = (run.results[0] for run in study.compare())
        self.assertAlmostEqual(
            mpor.exposure.collateral,
            float(D(1_000_000) * (1 - D("0.1") * D(2).sqrt())),
            places=8,
        )
        self.assertEqual(base.unmargined.collateral, mpor.unmargined.collateral)
        self.assertEqual(vm.exposure.collateral, 0)
        self.assertEqual(base.exposure.pfe, vm.exposure.pfe)
        long = ExposureStudy(source, MarginShocks(490)).run(Scenario.MPOR).results[0]
        self.assertEqual(long.binding_cap, "unmargined_ead")
        self.assertEqual(long.ead, long.unmargined.ead)
        (terms,) = source.portfolio.netting_sets
        floored = replace(source.portfolio, netting_sets=(replace(terms, remargin_days=5),))
        (row,) = SaccrEngine().calculate(floored)
        self.assertEqual(row.exposure.mpor_days, 14)
        self.assertAlmostEqual(
            row.exposure.collateral_value.items[0].applied_haircut,
            float(D("0.1") * D("1.4").sqrt()),
        )

    def test_posted_and_segregated_balances(self) -> None:
        portfolio = collateral_source(CollateralCase.FX_BOND).portfolio
        (bond,) = portfolio.collateral
        posted = replace(bond, direction="posted", purpose="independent")
        segregated = replace(posted, collateral_id="segregated", segregated=True)
        received = replace(
            segregated, collateral_id="received", direction="received", market_value=80_000
        )
        (row,) = SaccrEngine().calculate(
            replace(portfolio, collateral=(posted, segregated, received))
        )
        self.assertEqual(row.exposure.collateral_value.nica, -1_010_000)
        self.assertEqual(row.exposure.collateral_value.items[1].signed_adjusted, 0)
        (terms,) = portfolio.netting_sets
        posted_vm = replace(bond, direction="posted")
        unhedged = replace(terms, margin=Margin.BANK_POSTS, threshold=0)
        (row,) = SaccrEngine().calculate(
            replace(portfolio, collateral=(posted_vm,), netting_sets=(unhedged,))
        )
        self.assertIsNone(row.exposure.mpor_days)
        self.assertAlmostEqual(
            row.exposure.collateral_value.vm,
            -float(D(1_000_000) * (1 + D(".10") * D("25.9").sqrt())),
            places=8,
        )

    def test_exposure_currency_is_independent_of_reporting_currency(self) -> None:
        portfolio = collateral_source(CollateralCase.FX_BOND).portfolio
        (terms,) = portfolio.netting_sets
        source = replace(portfolio, netting_sets=(replace(terms, exposure_currency="EUR"),))
        (row,) = SaccrEngine().calculate(source)
        (item,) = row.exposure.collateral_value.items
        self.assertEqual(item.reporting_per_unit, 1.25)
        self.assertEqual(item.fx_haircut_10d, 0)
        self.assertEqual(item.signed_adjusted, 980_000)

    def test_reject_invalid_and_overlapping_inputs(self) -> None:
        portfolio = collateral_source(CollateralCase.BOND).portfolio
        (bond,) = portfolio.collateral
        (terms,) = portfolio.netting_sets
        for update, message in (
            ({"rating": "B+"}, "rating"),
            ({"segregated": True}, "segregation"),
            ({"market_value": -1}, "market_value"),
        ):
            with self.subTest(update=update), self.assertRaisesRegex(InputError, message):
                replace(bond, **update)
        for invalid, message in (
            (replace(portfolio, collateral=(bond, bond)), "duplicate collateral_id"),
            (
                replace(portfolio, collateral=(replace(bond, netting_set_id="missing"),)),
                "unknown netting",
            ),
            (replace(portfolio, collateral=(replace(bond, currency="JPY"),)), "missing FX rate"),
            (replace(portfolio, netting_sets=(replace(terms, vm=1),)), "overlap"),
            (
                replace(portfolio, netting_sets=(replace(terms, exposure_currency=None),)),
                "exposure_currency",
            ),
            (
                replace(portfolio, netting_sets=(replace(terms, margin=Margin.NONE, threshold=0),)),
                "VM direction",
            ),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(InputError, message):
                SaccrEngine().calculate(invalid)

    def test_demo_cash_migration_preserves_all_scenarios(self) -> None:
        source = demo_source()
        legacy = ExposureStudy(source).compare()
        self.assertEqual(
            [round(run.ead, 2) for run in legacy],
            [
                1_721_213_000.80,
                1_820_594_610.42,
                1_755_226_779.08,
            ],
        )
        portfolio = source.portfolio
        terms_list = []
        positions = []
        for terms in portfolio.netting_sets:
            terms_list.append(replace(terms, vm=0, nica=0, exposure_currency="USD"))
            for purpose, amount in (("vm", terms.vm), ("independent", terms.nica)):
                if amount:
                    positions.append(
                        CollateralPosition(
                            f"{terms.netting_set_id}:{purpose}",
                            terms.netting_set_id,
                            "USD",
                            "received" if amount > 0 else "posted",
                            purpose,
                            abs(amount),
                        )
                    )
        detailed = replace(portfolio, netting_sets=tuple(terms_list), collateral=tuple(positions))
        reloaded = parse_portfolio(portfolio_files(detailed))
        self.assertEqual(reloaded.portfolio, detailed)
        for scalar, itemised in zip(legacy, ExposureStudy(reloaded).compare()):
            self.assertEqual(
                [(row.ead, row.exposure.collateral) for row in scalar.results],
                [(row.ead, row.exposure.collateral) for row in itemised.results],
            )

    def test_inventory_hash_and_both_audit_views(self) -> None:
        source = collateral_source(CollateralCase.FX_BOND)
        files = portfolio_files(source.portfolio)
        output = BytesIO()
        study = ExposureStudy(source)
        study.write_audit(output, study.base)
        workbook = load_workbook(output, read_only=True)
        try:
            run = dict(workbook["Run"].values)
            rows = iter(workbook["Collateral"].values)
            headings = next(rows)
            as_calculated, unmargined = [dict(zip(headings, row)) for row in rows]
            self.assertEqual(
                run["sha256 collateral.csv"], sha256(files["collateral.csv"]).hexdigest()
            )
            self.assertEqual(as_calculated["exposure_view"], "as_calculated")
            self.assertEqual(as_calculated["signed_adjusted"], 900_000)
            self.assertEqual(unmargined["exposure_view"], "unmargined_cap")
            self.assertEqual(unmargined["haircut_days"], 259)
        finally:
            workbook.close()


if __name__ == "__main__":
    main()
