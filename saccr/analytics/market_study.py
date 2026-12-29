"""Shared evidence tables for flow diagnostics, valuations and numerical checks."""

from pathlib import Path
from typing import BinaryIO

from saccr.analytics.instruments import InstrumentStudy, instrument_checks
from saccr.analytics.market import FLOW_SEED, FlowStudy
from saccr.analytics.marks import MarkStudy, contracts
from saccr.reporting.report import audit_workbook, write_atomic, write_sheet


class MarketStudy:
    def __init__(self, seed: int = FLOW_SEED) -> None:
        self.flow = FlowStudy(seed)
        self.pricing = MarkStudy()
        self.checks = instrument_checks(InstrumentStudy())
        reports = self.flow.data["reports"]
        self.records = sum(r["records"] for r in reports)
        self.retained = sum(r["retained"] for r in reports)

    def write_audit(self, target: Path | BinaryIO) -> None:
        book = audit_workbook()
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
        write_sheet(book, "Inputs", (dict(field=k, value=v) for k, v in settings.items()))
        write_sheet(book, "Holdout", flow.rows)
        write_sheet(book, "Quantiles", flow.quantiles)
        write_sheet(book, "Coverage", flow.coverage)
        write_sheet(book, "Archives", flow.reports())
        write_sheet(book, "Contracts", contracts())
        write_sheet(book, "Marks EUR", pricing.marks)
        write_sheet(book, "Sets EUR", pricing.sets)
        write_sheet(book, "Curves EUR", pricing.rows)
        write_sheet(book, "Instrument checks", self.checks)
        write_atomic(target, book.save)
