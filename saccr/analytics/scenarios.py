"""Recalculate a fixed book under independent margin stresses."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import Enum
from math import fsum, isfinite
from pathlib import Path
from typing import BinaryIO

from saccr.core.domain import Portfolio, require
from saccr.core.engine import NettingSetExposure, SaccrEngine
from saccr.reporting.io import LoadedPortfolio
from saccr.reporting.report import Record, export_workbook


class Scenario(str, Enum):
    BASE = "base"
    MPOR = "mpor"
    VM = "vm"

    @property
    def label(self) -> str:
        return {
            Scenario.BASE: "Base",
            Scenario.MPOR: "MPOR stress",
            Scenario.VM: "Received VM stress",
        }[self]


@dataclass(frozen=True)
class MarginShocks:
    """Extra business days above effective MPOR and percentage of received VM kept."""

    extra_mpor_days: int = 10
    received_vm_percent: float = 50

    def __post_init__(self) -> None:
        require(
            type(self.extra_mpor_days) is int and self.extra_mpor_days >= 0,
            "MPOR increase must be a non-negative integer number of business days",
        )
        require(
            isfinite(self.received_vm_percent) and 0 <= self.received_vm_percent <= 100,
            "received VM retained must be between 0% and 100%",
        )


@dataclass(frozen=True)
class ScenarioRun:
    portfolio: Portfolio
    results: tuple[NettingSetExposure, ...]
    scenario: Scenario
    shocks: MarginShocks

    @property
    def ead(self) -> float:
        return fsum(row.ead for row in self.results)

    @property
    def assumption(self) -> str:
        if self.scenario is Scenario.MPOR:
            return f"Effective MPOR +{self.shocks.extra_mpor_days:,} business days"
        if self.scenario is Scenario.VM:
            return f"Retain {self.shocks.received_vm_percent:g}% of received VM"
        return "Original portfolio terms"

    def audit_metadata(self) -> Record:
        metadata: Record = {"scenario": self.scenario.value, "scenario_assumption": self.assumption}
        if self.scenario is Scenario.MPOR:
            metadata["extra_mpor_business_days"] = self.shocks.extra_mpor_days
        if self.scenario is Scenario.VM:
            metadata["received_vm_retained_percent"] = self.shocks.received_vm_percent
        return metadata


class ExposureStudy:
    """Keep one base run and apply each shock directly to its original inputs."""

    def __init__(self, source: LoadedPortfolio, shocks: MarginShocks = MarginShocks()) -> None:
        self.source = source
        self.shocks = shocks
        self._engine = SaccrEngine()
        self.base = self._calculate(source.portfolio, Scenario.BASE)

    def _calculate(self, portfolio: Portfolio, scenario: Scenario) -> ScenarioRun:
        return ScenarioRun(portfolio, self._engine.calculate(portfolio), scenario, self.shocks)

    def run(self, scenario: Scenario) -> ScenarioRun:
        if scenario is Scenario.BASE:
            return self.base
        portfolio = self.source.portfolio
        positions = portfolio.collateral
        if scenario is Scenario.MPOR:
            # Use calculated MPOR so supervisory floors apply before the stress.
            mpor = {
                row.terms.netting_set_id: row.exposure.mpor_days
                for row in self.base.results
                if row.exposure.mpor_days is not None
            }
            terms = tuple(
                replace(
                    terms,
                    estimated_mpor_days=mpor[terms.netting_set_id] + self.shocks.extra_mpor_days,
                )
                if terms.netting_set_id in mpor
                else terms
                for terms in portfolio.netting_sets
            )
        else:
            retained = self.shocks.received_vm_percent / 100
            terms = tuple(
                replace(terms, vm=terms.vm * retained) if terms.vm > 0 else terms
                for terms in portfolio.netting_sets
            )
            positions = tuple(
                replace(position, market_value=position.market_value * retained)
                if position.purpose == "vm" and position.direction == "received"
                else position
                for position in positions
            )
        return self._calculate(
            replace(portfolio, netting_sets=terms, collateral=positions), scenario
        )

    def compare(self) -> tuple[ScenarioRun, ...]:
        return tuple(self.run(scenario) for scenario in Scenario)

    def write_audit(self, target: Path | BinaryIO, run: ScenarioRun) -> None:
        export_workbook(
            target,
            run.portfolio,
            run.results,
            self.source.source_hashes,
            scenario=run.audit_metadata(),
        )
