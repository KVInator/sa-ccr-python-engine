"""Reconcile production risk stages against frozen external outputs and CRE99."""

import json
from dataclasses import asdict
from importlib.resources import files
from math import exp, isfinite, sqrt
from pathlib import Path
from typing import BinaryIO

from openpyxl import Workbook

from saccr.core.domain import require
from saccr.core.engine import NettingSetExposure, SaccrEngine
from saccr.reporting.report import Record, _sheet, write_atomic
from saccr.validation.benchmark_cases import BenchmarkCase, benchmark_cases


def _values(result: NettingSetExposure) -> dict[str, float]:
    risk = result.exposure
    stages = {
        "unsecured": risk.market_value - risk.collateral,
        "rc": risk.replacement_cost,
        "addon": risk.addon,
        "multiplier": risk.multiplier,
        "pfe": risk.pfe,
        "ead": risk.ead,
    }
    for trade in risk.trades:
        name = trade.trade_id
        stages.update(
            {
                f"{name}.adjusted": trade.adjusted_notional,
                f"{name}.delta": trade.supervisory_delta,
                f"{name}.mf": trade.maturity_factor,
                f"{name}.effective": trade.effective_notional,
            }
        )
    return stages


def _compare(name: str, stage: str, actual: float, reference: float, tolerance: float) -> Record:
    difference = actual - reference
    require(isfinite(difference), f"{name}: invalid {stage} comparison")
    return dict(
        case=name,
        stage=stage,
        engine=actual,
        reference=reference,
        difference=difference,
        tolerance=tolerance,
        match=abs(difference) <= tolerance,
    )


def _bridge(case: BenchmarkCase, engine: float, external: float) -> Record:
    """Reprice zero-mark six-month diagnostics with only duration aligned first."""
    trades = case.portfolio.trades
    # External cross terms imply correlations 1 for buckets 1/2 and 0 for 1/3.
    front = 10e6 * (1 - exp(-0.05 * 0.5)) / 0.05 * sqrt(0.5)
    back = 0.0
    rho = 0.0
    if len(trades) == 2:
        end = trades[1].end_years
        back = 10e6 * (1 - exp(-0.05 * end)) / 0.05
        rho = 1.0 if end == 4 else 0.0

    def amount(short: float, correlation: float) -> float:
        return 1.4 * 0.005 * sqrt(short**2 + back**2 - 2 * correlation * short * back)

    original = amount(10e6 * sqrt(0.5) * sqrt(0.5), rho)
    adjusted = amount(front, rho)
    aligned = amount(front, 0.7 if rho else 0.3)
    require(
        abs(original - external) < 1e-6 and abs(aligned - engine) < 1e-6,
        f"{case.name}: attribution does not reconcile",
    )
    return dict(
        case=case.name,
        external=external,
        duration=adjusted - original,
        aggregation=aligned - adjusted,
        engine=engine,
        difference=engine - external,
    )


class BenchmarkStudy:
    """Compare pre-cap EAD only. The external module has no cap calculation."""

    def __init__(self, reference: Path | None = None):
        path = reference or files("saccr").joinpath("data", "reference.json")
        snapshot = json.loads(path.read_text(encoding="utf-8"))
        self.revision = snapshot["revision"]
        self.cases = benchmark_cases()
        self.summary: list[Record] = []
        self.stages: list[Record] = []
        self.published: list[Record] = []
        self.bridges: list[Record] = []
        require(set(snapshot["cases"]) == {c.name for c in self.cases}, "reference case mismatch")
        engine = SaccrEngine()
        for case in self.cases:
            record = snapshot["cases"][case.name]
            require(case.digest == record["sha256"], f"{case.name}: stale reference inputs")
            (result,) = engine.calculate(case.portfolio)
            self._record(case, result, record["values"])

    def _record(
        self, case: BenchmarkCase, result: NettingSetExposure, expected: dict[str, float]
    ) -> None:
        actual = _values(result)
        require(actual.keys() == expected.keys(), f"{case.name}: reference stages differ")
        comparisons = []
        for stage, value in actual.items():
            unitless = stage == "multiplier" or stage.endswith((".delta", ".mf"))
            comparisons.append(
                _compare(case.name, stage, value, expected[stage], 1e-12 if unitless else 1e-6)
            )
        self.stages.extend(comparisons)
        if case.published:
            for stage, value in zip(("rc", "addon", "ead"), case.published):
                self.published.append(
                    _compare(
                        case.name, stage, actual[stage], 1000 * value, 0 if stage == "rc" else 500
                    )
                )
        if case.family == "Boundary" and case.portfolio.trades[0].end_years == 0.5:
            self.bridges.append(_bridge(case, actual["ead"], expected["ead"]))
        failed = [r["stage"] for r in comparisons if not r["match"]]
        first = next((s for s in failed if "." in s), failed[0] if failed else None)
        self.summary.append(
            dict(
                case=case.name,
                family=case.family,
                direction=case.name.split(" / ")[0] if case.family == "Sweep" else None,
                days=result.exposure.mpor_days,
                collateral=result.exposure.collateral,
                rc=actual["rc"],
                pfe=actual["pfe"],
                engine=actual["ead"],
                external=expected["ead"],
                difference=actual["ead"] - expected["ead"],
                first_gap=first,
                match=not failed,
                final_ead=result.ead,
                cap_binding=result.binding_cap is not None,
                sha256=case.digest,
            )
        )

    def family(self, name: str) -> list[Record]:
        return [r for r in self.summary if r["family"] == name]

    def write_audit(self, target: Path | BinaryIO) -> None:
        book = Workbook(write_only=True)
        book.properties.creator = "SA-CCR Python Engine"
        _sheet(
            book,
            "Run",
            [
                dict(
                    source="https://github.com/sa-ccr/sa-ccr-python",
                    revision=self.revision,
                    currency="USD",
                    comparison="Before caps",
                    cases=len(self.cases),
                    stages=len(self.stages),
                    matching_cases=sum(r["match"] for r in self.summary),
                )
            ],
        )
        for name, rows in (
            ("Cases", self.summary),
            ("Stages", self.stages),
            ("Published", self.published),
            ("Attribution", self.bridges),
        ):
            _sheet(book, name, rows)
        _sheet(
            book,
            "Trades",
            (dict(case=c.name, **asdict(t)) for c in self.cases for t in c.portfolio.trades),
        )
        _sheet(
            book,
            "Terms",
            (
                {"case": c.name, **asdict(t), "margin": t.margin.value}
                for c in self.cases
                for t in c.portfolio.netting_sets
            ),
        )
        _sheet(
            book,
            "FX",
            (
                dict(
                    case=c.name, as_of=c.portfolio.fx.as_of.isoformat(), currency=k, usd_per_unit=v
                )
                for c in self.cases
                for k, v in c.portfolio.fx.rates.items()
            ),
        )
        write_atomic(target, book.save)
