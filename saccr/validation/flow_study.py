"""Offline replay of empirical validation and matched FX exposure sensitivity."""

from datetime import date
from math import fsum
from pathlib import Path
from typing import BinaryIO

from saccr.analytics.market import snapshot
from saccr.core.domain import FxSnapshot, NettingTerms, Portfolio, Trade, require
from saccr.core.engine import SaccrEngine
from saccr.reporting.report import audit_workbook, write_atomic, write_sheet


def size_book(amounts: list[float]) -> Portfolio:
    """Vary size alone across 100 one-year forwards on a fixed rank grid."""
    require(len(amounts) == 100, "Expected 100 FX size quantiles")
    fx = FxSnapshot(date(2026, 12, 15), "USD", {"EUR": 1.1172, "USD": 1.0})
    terms = tuple(NettingTerms("Dealer", f"Set {i + 1}", True) for i in range(10))
    trades = tuple(
        Trade(
            f"FX-{i + 1}",
            "Dealer",
            terms[i % 10].netting_set_id,
            "fx_forward",
            "short_first" if i // 10 in (1, 4, 7) else "long_first",
            0.0,
            1.0,
            "EUR",
            notional=x / fx.rates["EUR"],
            currency_2="USD",
            notional_2=x,
        )
        for i, x in enumerate(amounts)
    )
    return Portfolio(fx, trades, terms)


class FlowValidation:
    def __init__(self):
        self.data = snapshot("flow_validation.json")
        self.selected = self.data["selected"]
        self.models = [r["model"] for r in self.data["ranking"]]
        self.exposures = []
        self.sets = []
        engine = SaccrEngine()
        for period in ("Replay", "Retest"):
            for model in ["Observed", *self.models]:
                rows = self.section("quantiles", period, model)
                amounts = [r["usd"] for r in sorted(rows, key=lambda x: x["percentile"])]
                results = engine.calculate(size_book(amounts))
                ead = fsum(r.ead for r in results)
                if model == "Observed":
                    reference = ead
                self.exposures.append(
                    dict(
                        period=period,
                        series=model,
                        gross=fsum(amounts),
                        ead=ead,
                        difference=ead - reference,
                        gap=ead / reference - 1,
                    )
                )
                self.sets.extend(
                    dict(period=period, series=model, set_id=r.terms.netting_set_id, ead=r.ead)
                    for r in results
                )

    def section(self, key: str, period: str, model: str | None = None) -> list[dict]:
        return [
            r
            for r in self.data[key]
            if r["period"] == period and (model is None or r.get("series", r.get("model")) == model)
        ]

    def comparison(self, period: str, model: str) -> list[dict]:
        rows = []
        for score in self.section("scores", period):
            name = score["model"]
            if name in ("Conditional", model):
                exposure = next(
                    r for r in self.exposures if r["period"] == period and r["series"] == name
                )
                rows.append(dict(**score, ead=exposure["ead"], ead_gap=exposure["gap"]))
        return rows

    def write_audit(self, target: Path | BinaryIO) -> None:
        book = audit_workbook()
        settings = dict(
            seed=self.data["seed"],
            challenger=self.selected,
            retained_model="Conditional",
            bootstrap_low=self.data["interval"][0],
            bootstrap_high=self.data["interval"][1],
            book="100 synthetic 1Y EUR/USD trades, ten sets, zero marks and collateral",
            eur_usd=1.1172,
        )
        write_sheet(book, "Study", (dict(field=k, value=v) for k, v in settings.items()))
        for key, rows in self.data.items():
            if isinstance(rows, list) and key != "interval":
                write_sheet(book, key.title(), rows)
        write_sheet(book, "Exposure USD", self.exposures)
        write_sheet(book, "Sets USD", self.sets)
        write_atomic(target, book.save)
