"""Revalue one fixed EUR swap book from trade-keyed pricing snapshots."""

import json
from dataclasses import replace
from datetime import date
from hashlib import sha256
from math import fsum, isfinite

from saccr.analytics.market import snapshot
from saccr.core.domain import FxSnapshot, Margin, NettingTerms, Portfolio, Trade, require
from saccr.core.engine import SaccrEngine

AS_OF = date(2026, 12, 11)
START = date(2026, 12, 18)
CURVES = (0.02, 0.03, 0.04)


def contracts():
    for i, tenor in enumerate((1, 2, 3, 5, 7, 10)):
        for j in range(4):
            yield dict(
                trade_id=f"EUR-{i + 1}-{j + 1}",
                set_id=f"CSA-{j + 1}",
                start=str(START),
                end=str(START.replace(year=START.year + tenor)),
                coupon=0.0275 + 0.0025 * (i % 3),
                direction="pay_fixed" if (i + j) % 3 else "receive_fixed",
                notional=(5 + i + j) * 1e6,
            )


def fingerprint():
    return sha256(json.dumps(list(contracts()), sort_keys=True).encode()).hexdigest()


def swap_book():
    def time(day):
        return (date.fromisoformat(day) - AS_OF).days / 365

    trades = tuple(
        Trade(
            c["trade_id"],
            "Dealer",
            c["set_id"],
            "irs",
            c["direction"],
            0,
            time(c["end"]),
            "EUR",
            notional=c["notional"],
            start_years=time(c["start"]),
            end_years=time(c["end"]),
        )
        for c in contracts()
    )
    terms = tuple(
        NettingTerms(
            "Dealer", f"CSA-{i + 1}", True, Margin.TWO_WAY, vm=i * 50000.0, threshold=25000.0
        )
        for i in range(4)
    )
    return Portfolio(FxSnapshot(AS_OF, "EUR", {"EUR": 1.0}), trades, terms)


def apply_marks(book, scenario):
    require(
        scenario["as_of"] == str(book.fx.as_of)
        and scenario["currency"] == book.fx.reporting_currency,
        "mark date or currency mismatch",
    )
    require(scenario["contracts"] == fingerprint() and book == swap_book(), "swap book mismatch")
    marks = {}
    for row in scenario["marks"]:
        key = row["trade_id"]
        value = row["npv"]
        require(
            key not in marks and type(value) in (float, int) and isfinite(value),
            "invalid or duplicate mark",
        )
        marks[key] = value
    require(marks.keys() == {t.trade_id for t in book.trades}, "incomplete mark coverage")
    return replace(
        book, trades=tuple(replace(t, market_value=marks[t.trade_id]) for t in book.trades)
    )


class MarkStudy:
    def __init__(self, source=None):
        self.source = snapshot("swap_marks.json") if source is None else source
        self.book = swap_book()
        self.sets = []
        self.rows = []
        self.marks = []
        engine = SaccrEngine()
        scenarios = self.source["scenarios"]
        require([s["rate"] for s in scenarios] == list(CURVES), "unexpected curve grid")
        for scenario in scenarios:
            rate = scenario["rate"]
            marked = apply_marks(self.book, scenario)
            self.marks.extend(dict(rate=rate, **row) for row in scenario["marks"])
            results = engine.calculate(marked)
            for result in results:
                e = result.exposure
                self.sets.append(
                    dict(
                        rate=rate,
                        set_id=result.terms.netting_set_id,
                        vm=result.terms.vm,
                        mark=e.market_value,
                        rc=e.replacement_cost,
                        addon=e.addon,
                        pfe=e.pfe,
                        before_cap=e.ead,
                        ead=result.ead,
                        cap=result.binding_cap,
                    )
                )
            self.rows.append(
                dict(
                    rate=rate,
                    **{
                        k: fsum(r[k] for r in self.sets if r["rate"] == rate)
                        for k in ("mark", "rc", "addon", "pfe", "before_cap", "ead")
                    },
                    caps=sum(r.binding_cap is not None for r in results),
                )
            )
        for row in self.rows:
            row["change"] = row["ead"] - self.rows[1]["ead"]
