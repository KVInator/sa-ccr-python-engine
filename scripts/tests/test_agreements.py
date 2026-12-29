"""Independent swap checks for agreement coverage and signed allocation."""

import unittest
from dataclasses import replace
from io import BytesIO
from math import exp, sqrt

from openpyxl import load_workbook

from saccr import InputError, SaccrEngine
from saccr.analytics.agreement_study import AgreementCase as Case
from saccr.analytics.agreement_study import AgreementRun, agreement_source
from saccr.collateral.agreements import AgreementEngine, Membership
from saccr.core.domain import NettingTerms
from saccr.reporting.io import agreement_files, parse_agreements, parse_portfolio

# One-year supervisory duration times 0.5% per million of swap notional.
UNIT = 1e6 * (1 - exp(-0.05)) / 0.05 * 0.005


def evaluate(book):
    return AgreementEngine().evaluate(book)[0]


class AgreementChecks(unittest.TestCase):
    def test_within(self):
        for case, notional in (
            (Case.SINGLE, 8 * 0.3),
            (Case.SAME, 8 * 0.3),
            (Case.SPLIT, 12 * 0.3 + 4 * 1.5 * sqrt(20 / 250)),
            (Case.MIXED, 12 * 0.3 + 4),
        ):
            with self.subTest(case=case):
                r = evaluate(agreement_source(case).book)
                self.assertEqual(r.replacement_cost, 20000)
                self.assertAlmostEqual(r.pfe, UNIT * notional, places=7)
                self.assertAlmostEqual(r.cap.ead, 1.4 * (20000 + 8 * UNIT), places=7)
                self.assertAlmostEqual(r.ead, 1.4 * (20000 + notional * UNIT), places=7)

    def test_mpor_floor_and_cap(self):
        book = agreement_source(Case.SAME).book
        a, b = book.agreements
        changed = replace(
            book,
            agreements=(
                replace(a, threshold=30000),
                replace(b, minimum_transfer=20000, qualifying_disputes=3),
            ),
        )
        r = evaluate(changed)
        self.assertEqual(r.replacement_cost, 50000)
        self.assertAlmostEqual(r.pfe, evaluate(agreement_source(Case.SPLIT).book).pfe)
        self.assertEqual(r.ead, r.cap.ead)
        self.assertLess(r.ead, r.before_cap)

    def test_signed_allocation(self):
        book = agreement_source(Case.RECEIVED).book

        def adjusted(v, addon):
            return addon * (0.05 + 0.95 * exp(min(v, 0) / (1.9 * addon)))

        for c, rc, allocation in [
            (0, 120000, [0, 0]),
            (60000, 60000, [60000, 0]),
            (160000, 0, [140000, 20000]),
            (-20000, 120000, [0, -20000]),
            (-40000, 120000, [0, -40000]),
            (-60000, 140000, [None, None]),
        ]:
            with self.subTest(c=c):
                a = replace(book.agreements[0], nica=c)
                r = evaluate(replace(book, agreements=(a,), collateral=()))
                self.assertEqual(r.replacement_cost, rc)
                self.assertEqual([g.allocated for g in r.groups], allocation)
                x, y = allocation
                pfe = (
                    16 * UNIT
                    if x is None
                    else adjusted(120000 - x, 12 * UNIT) + adjusted(-40000 - y, 4 * UNIT)
                )
                self.assertAlmostEqual(r.pfe, pfe, places=7)
                self.assertAlmostEqual(r.ead, 1.4 * (rc + pfe), places=7)

    def test_three_sets_and_order(self):
        b = agreement_source(Case.RECEIVED).book
        p = b.portfolio
        third = replace(p.trades[0], trade_id="Other", market_value=60000, netting_set_id="C")
        p = replace(
            p,
            trades=(third, *reversed(p.trades)),
            netting_sets=(NettingTerms("CP", "C", True), *p.netting_sets),
        )
        b = replace(b, portfolio=p, memberships=(*b.memberships, Membership("Other", "VM1")))
        self.assertEqual([g.allocated for g in evaluate(b).groups], [40000, 0, 20000])
        with self.assertRaisesRegex(InputError, "complete legal sets"):
            evaluate(
                replace(
                    b,
                    portfolio=replace(p, trades=(*p.trades, replace(third, trade_id="Uncovered"))),
                    memberships=(*b.memberships, Membership("Uncovered")),
                )
            )

    def test_reject_bad_links(self):
        b = agreement_source(Case.SAME).book
        a, d = b.agreements
        for bad in (
            replace(b, memberships=b.memberships[:1]),
            replace(b, memberships=b.memberships * 2),
            replace(b, agreements=(a, replace(d, counterparty_id="Other"))),
            replace(b, agreements=(a,)),
            replace(b, collateral=b.collateral * 2),
        ):
            with self.assertRaises(InputError):
                evaluate(bad)
        with self.assertRaises(InputError):
            parse_portfolio(agreement_files(b))

    def test_require_explicit_coverage_column(self):
        files = agreement_files(agreement_source(Case.MIXED).book)
        files["memberships.csv"] = b"trade_id\nPay\nReceive\n"
        with self.assertRaisesRegex(InputError, "agreement_id"):
            parse_agreements(files)

    def test_inventory_cap_and_legacy_parity(self):
        b = agreement_source(Case.SINGLE).book
        position = replace(
            b.collateral[0],
            kind="sovereign_bond",
            rating="AAA",
            issuer="Example",
            residual_maturity_years=2,
        )
        r = evaluate(replace(b, collateral=(position,)))
        legacy = replace(
            b.portfolio,
            netting_sets=(replace(b.agreements[0], netting_set_id="A"),),
            collateral=(replace(position, netting_set_id="A"),),
        )
        old = SaccrEngine().calculate(legacy)[0]
        self.assertEqual(r.ead, old.ead)
        self.assertEqual(r.cap.ead, old.unmargined.ead)
        self.assertLess(r.cap.collateral, r.balances["VM1"].net)

    def test_workbook(self):
        for case in Case:
            source = agreement_source(case)
            self.assertEqual(parse_agreements(agreement_files(source.book)), source)
            run = AgreementRun(source)
            data = BytesIO()
            run.write_audit(data)
            workbook = load_workbook(data)
            meta = dict(workbook["Run"].values)
            self.assertAlmostEqual(meta["portfolio_ead"], run.ead)
            for name, digest in source.source_hashes.items():
                self.assertEqual(meta["sha256 " + name], digest)
            self.assertAlmostEqual(
                sum(row[-1] for row in list(workbook["PFE groups"].values)[1:]), run.results[0].pfe
            )
            self.assertEqual(workbook["Coverage"].max_row, 3)


if __name__ == "__main__":
    unittest.main()
