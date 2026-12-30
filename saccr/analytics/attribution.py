"""Reprice a matched book and explain the difference between two exposure dates."""

from datetime import date, timedelta
from math import comb, copysign, fsum

from saccr import SaccrEngine
from saccr.analytics.valuation import FACTORS, Market, price
from saccr.core.domain import FxSnapshot, Margin, NettingTerms, Portfolio

OPEN = date(2026, 12, 7)
BOOKS = {
    "A1": "irs ois fra swaption Runoff fx_forward",
    "A2": "cap floor fx_option",
    "B1": "cds cds_index equity_forward commodity_forward",
    "B2": "equity_option commodity_option",
}
VM = dict(A1=-100000, A2=200000, B1=0, B2=1500000)


def snapshot(
    day: int,
    active,
    vm: dict,
    *,
    runoff=True,
    new=True,
    transfer=True,
    scale=1,
    frequency=1,
    market=None,
    origin=OPEN,
):
    m = market or Market.scenario(active, scale)
    trades = []
    periods = []
    for key, names in BOOKS.items():
        for name in names.split():
            if (name == "Runoff" and (day >= 2 or not runoff)) or (
                name == "commodity_option" and not new
            ):
                continue
            book = "A2" if transfer and name == "fx_forward" else key
            trade, schedule = price(name, book, m, day / 365)
            periods.extend(schedule)
            trades.append(trade)
    terms = tuple(
        NettingTerms(
            k[0],
            k,
            True,
            Margin.TWO_WAY,
            vm=vm[k],
            threshold=50000,
            minimum_transfer=25000,
            remargin_days=frequency,
        )
        for k in BOOKS
    )
    return Portfolio(
        FxSnapshot(origin + timedelta(days=day), "USD", {"USD": 1, "EUR": m.fx}),
        tuple(trades),
        terms,
        tuple(periods),
    )


def margin_call(mark: float, term: NettingTerms, day: int) -> float:
    target = copysign(max(abs(mark) - term.threshold, 0), mark)
    amount = target - term.vm
    return 0.0 if day % term.remargin_days or abs(amount) < term.minimum_transfer else amount


def replay(frequency: int):
    if frequency not in (1, 2, 4):
        raise ValueError("Choose a one, two or four day call interval")
    vm = VM.copy()
    ledger = []
    for day in range(1, 5):
        portfolio = snapshot(
            day, FACTORS, vm, new=day >= 3, transfer=day >= 3, scale=day / 4, frequency=frequency
        )
        for term in portfolio.netting_sets:
            key = term.netting_set_id
            mark = fsum(t.market_value for t in portfolio.trades if t.netting_set_id == key)
            amount = margin_call(mark, term, day)
            vm[key] += amount
            ledger.append(
                dict(
                    date=str(portfolio.fx.as_of), book=key, mark=mark, call=amount, balance=vm[key]
                )
            )
    return vm, ledger


class Attribution:
    def __init__(self, frequency: int = 1):
        self.frequency = frequency
        self.sets = []
        self.marks = []
        self.bridge = []
        vm, self.calls = replay(frequency)
        engine = SaccrEngine()

        def evaluate(label, day, active=(), balances=VM, new=False, transfer=False, runoff=False):
            p = snapshot(
                day,
                active,
                balances,
                new=new,
                transfer=transfer,
                runoff=runoff,
                frequency=frequency,
            )
            results = engine.calculate(p)
            total = fsum(r.ead for r in results)
            if label:
                for r in results:
                    x = r.exposure
                    self.sets.append(
                        dict(
                            stage=label,
                            counterparty=r.terms.counterparty_id,
                            book=r.terms.netting_set_id,
                            mpor_days=x.mpor_days,
                            mark=x.market_value,
                            vm=r.terms.vm,
                            rc=x.replacement_cost,
                            addon=x.addon,
                            pfe=x.pfe,
                            cap=r.ead - x.ead,
                            ead=r.ead,
                        )
                    )
                for t in p.trades:
                    self.marks.append(
                        dict(
                            stage=label, book=t.netting_set_id, trade=t.trade_id, usd=t.market_value
                        )
                    )
                previous = self.bridge[-1]["ead"] if self.bridge else total
                self.bridge.append(dict(stage=label, ead=total, change=total - previous))
            return total

        evaluate("Opening", 0, runoff=True)
        evaluate("Runoff", 0)
        evaluate("Time", 4)
        evaluate("New trade", 4, new=True)
        start = evaluate("Netting transfer", 4, new=True, transfer=True)
        n = len(FACTORS)
        values = {0: start}
        prefix = 0
        for i, key in enumerate(FACTORS):
            prefix |= 1 << i
            values[prefix] = evaluate(key, 4, FACTORS[: i + 1], VM, True, True)
        evaluate("Margin replay", 4, FACTORS, vm, True, True)
        for mask in range(1, 1 << n):
            if mask not in values:
                values[mask] = evaluate(
                    None, 4, [k for i, k in enumerate(FACTORS) if mask & (1 << i)], VM, True, True
                )
        self.effects = market_effects(values)

    def write_audit(self, target):
        from dataclasses import asdict

        from saccr.reporting.report import write_study

        write_study(
            target,
            (
                (
                    "Run",
                    [
                        dict(
                            call_interval=self.frequency,
                            mpor_days=self.sets[0]["mpor_days"],
                            source="Synthetic",
                            currency="USD",
                        )
                    ],
                ),
                ("Bridge", self.bridge),
                ("Factors", self.effects),
                ("Sets", self.sets),
                ("Marks", self.marks),
                ("Calls", self.calls),
                (
                    "Markets",
                    [
                        dict(
                            date=str(OPEN + timedelta(days=d)),
                            **asdict(Market.scenario(FACTORS, d / 4)),
                        )
                        for d in range(5)
                    ],
                ),
            ),
        )


def market_effects(values: dict[int, float]) -> list[dict]:
    n = len(FACTORS)
    start = values[0]
    effects = []
    for i, key in enumerate(FACTORS):
        bit = 1 << i
        shapley = fsum(
            (values[j | bit] - values[j]) / (n * comb(n - 1, j.bit_count()))
            for j in values
            if not j & bit
        )
        effects.append(
            dict(
                factor=key,
                isolated=values[bit] - start,
                sequential=values[2 * bit - 1] - values[bit - 1],
                shapley=shapley,
            )
        )
    if abs(fsum(r["shapley"] for r in effects) - (values[(1 << n) - 1] - start)) > 0.005:
        raise ArithmeticError("Market attribution failed to reconcile")

    return effects
