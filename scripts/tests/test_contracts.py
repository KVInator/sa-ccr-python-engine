"""Compatibility checks for the portfolio and Excel formats."""

import json
import unittest
from io import BytesIO

from openpyxl import load_workbook

from saccr import InputError
from saccr.analytics.instruments import instrument_portfolio
from saccr.reporting.io import parse_portfolio, portfolio_files
from saccr.reporting.report import audit_workbook


class ContractTests(unittest.TestCase):
    def test_legacy_and_versioned_inputs(self):
        files = portfolio_files(instrument_portfolio())
        legacy = parse_portfolio(files)
        meta = json.loads(files["portfolio.json"])
        for version in ("1.0", "2.0", 1, None):
            with self.subTest(version=version):
                files["portfolio.json"] = json.dumps(dict(meta, schema_version=version)).encode()
                if version == "1.0":
                    self.assertEqual(parse_portfolio(files).portfolio, legacy.portfolio)
                else:
                    with self.assertRaisesRegex(InputError, "schema_version"):
                        parse_portfolio(files)

    def test_audit_metadata_survives_serialisation(self):
        out = BytesIO()
        book = audit_workbook()
        book.create_sheet("Run")
        book.save(out)
        self.assertEqual(load_workbook(out).properties.subject, "SA-CCR audit schema 1.0")
