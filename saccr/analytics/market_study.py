"""Shared evidence tables for flow diagnostics, valuations and numerical checks."""

from openpyxl import Workbook

from saccr.analytics.instruments import InstrumentStudy, instrument_checks
from saccr.analytics.market import FlowStudy
from saccr.analytics.marks import MarkStudy, contracts
from saccr.reporting.report import _sheet, write_atomic


class MarketStudy:
    def __init__(self, seed=20261211):
        self.flow = FlowStudy(seed)
        self.pricing = MarkStudy()
        self.checks = instrument_checks(InstrumentStudy())
        reports = self.flow.data["reports"]
        self.records = sum(r["records"] for r in reports)
        self.retained = sum(r["retained"] for r in reports)

    def write_audit(self, target):
        book = Workbook(write_only=True)
        flow = self.flow
        pricing = self.pricing
        settings = dict(
            seed=flow.seed,
            draws_per_family=flow.size,
            holdout_start=flow.data["split"],
            fx_date=flow.data["fx_day"],
            ecb=flow.data["ecb"],
            quantlib=pricing.source["quantlib"],
            as_of=str(pricing.book.fx.as_of),
            currency=pricing.book.fx.reporting_currency,
            contract_hash=pricing.source["scenarios"][0]["contracts"],
            **flow.data["fx"],
        )
        _sheet(book, "Inputs", (dict(field=k, value=v) for k, v in settings.items()))
        _sheet(book, "Holdout", flow.rows)
        _sheet(book, "Quantiles", flow.quantiles)
        _sheet(book, "Coverage", flow.coverage)
        _sheet(book, "Archives", flow.reports())
        _sheet(book, "Contracts", contracts())
        _sheet(book, "Marks EUR", pricing.marks)
        _sheet(book, "Sets EUR", pricing.sets)
        _sheet(book, "Curves EUR", pricing.rows)
        _sheet(book, "Instrument checks", self.checks)
        write_atomic(target, book.save)
