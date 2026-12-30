"""Matched historical changes on a fixed synthetic portfolio."""

import csv
from dataclasses import astuple
from datetime import date, timedelta
from hashlib import sha256
from math import fsum, isfinite
from pathlib import Path

from saccr import SaccrEngine
from saccr.analytics.attribution import BOOKS, margin_call, market_effects, snapshot
from saccr.analytics.market import snapshot as evidence
from saccr.analytics.valuation import FACTORS, Market
from saccr.reporting.report import audit_workbook, write_atomic, write_sheet

SERIES = ("DGS1", "DGS2", "DEXUSEU", "SP500", "DCOILWTICO", "VIXCLS", "BAA10Y")
STARTS = ("2020-02-03", "2022-02-01", "2023-02-01", "2024-07-01", "2025-03-03")


def observations(root: Path):
    series = {}
    for key in SERIES:
        data = {}
        with (root / f"{key}.csv").open(encoding="utf-8-sig") as stream:
            for row in csv.DictReader(stream):
                if row[key] in ("", "."):
                    continue
                day = date.fromisoformat(row["observation_date"])
                x = float(row[key])
                if day in data or not isfinite(x):
                    raise ValueError(f"{key}: bad observation {day}")
                data[day] = x
        series[key] = data
    return {
        day: tuple(series[k][day] for k in SERIES)
        for day in sorted(set.intersection(*(set(d) for d in series.values())))
        if day.weekday() < 5
    }


def rebase(row, base) -> Market:
    a, b, fx, stock, oil, vol, spread = row
    shift = (a - base[0]) / 100
    if min(fx, stock, oil, vol, spread, *base[2:]) <= 0:
        raise ValueError("Positive proxy levels required")
    return Market(
        shift,
        (b - base[1]) / 100 - shift,
        1.1 * fx / base[2],
        100 * stock / base[3],
        70 * oil / base[4],
        vol / 100,
        spread / 100,
    )


def window(panel, first):
    days = [d for d in panel if first <= d < first + timedelta(days=75)]
    if len(days) < 45 or (days[0] - first).days > 4 or (days[-1] - first).days < 69:
        raise ValueError(f"Incomplete window {first}")
    markets = [rebase(panel[d], panel[days[0]]) for d in days]
    digest = sha256("".join(f"{d},{panel[d]}\n" for d in days).encode()).hexdigest()
    engine = SaccrEngine()

    def portfolio(i, m, vm):
        return snapshot(
            (days[i] - days[0]).days,
            (),
            vm,
            runoff=False,
            new=False,
            transfer=False,
            market=m,
            origin=days[0],
        )

    def totals(p):
        results = engine.calculate(p)
        return dict(
            ead=fsum(r.ead for r in results),
            rc=fsum(r.exposure.replacement_cost for r in results),
            pfe=fsum(r.exposure.pfe for r in results),
            cap=fsum(r.ead - r.exposure.ead for r in results),
        )

    vm = dict.fromkeys(BOOKS, 0.0)
    daily = []
    calls = []
    for i, (day, m) in enumerate(zip(days, markets, strict=True)):
        p = portfolio(i, m, vm)
        before = totals(p)["ead"]
        for t in p.netting_sets:
            k = t.netting_set_id
            mark = fsum(x.market_value for x in p.trades if x.netting_set_id == k)
            cash = margin_call(mark, t, i)
            vm[k] += cash
            calls.append(dict(date=str(day), book=k, mark=mark, call=cash, balance=vm[k]))
        if i == 0:
            opening = vm.copy()
        frozen = totals(portfolio(i, m, opening))["ead"]
        daily.append(
            dict(
                date=str(day),
                frozen=frozen,
                before=before,
                **totals(portfolio(i, m, vm)),
                vm=fsum(vm.values()),
            )
        )
    values = {}
    for mask in range(1 << len(FACTORS)):
        m = Market(
            *(
                y if mask & (1 << i) else x
                for i, (x, y) in enumerate(
                    zip(astuple(markets[0]), astuple(markets[-1]), strict=True)
                )
            )
        )
        values[mask] = totals(portfolio(-1, m, opening))["ead"]
    end = daily[-1]
    summary = dict(
        start=str(days[0]),
        end=str(days[-1]),
        observations=len(days),
        opening=daily[0]["ead"],
        roll=values[0] - daily[0]["ead"],
        market=end["frozen"] - values[0],
        margin=end["ead"] - end["frozen"],
        closing=end["ead"],
        peak=max(r["ead"] for r in daily),
        sha256=digest,
    )
    return dict(summary=summary, daily=daily, calls=calls, effects=market_effects(values))


def build(root: Path):
    panel = observations(root)
    return [window(panel, date.fromisoformat(s)) for s in STARTS]


class HistoricalStudy:
    def __init__(self, windows=None):
        self.windows = evidence("history.json") if windows is None else windows
        self.summary = [w["summary"] for w in self.windows]

    def write_audit(self, target):
        book = audit_workbook()
        write_sheet(
            book,
            "Run",
            [
                dict(
                    series=", ".join(SERIES),
                    currency="USD",
                    call_interval=1,
                    mpor_days=10,
                    calendar="Common observations",
                    threshold=50000,
                    mta=25000,
                )
            ],
        )
        write_sheet(book, "Windows", self.summary)
        for key in ("daily", "calls", "effects"):
            write_sheet(
                book,
                key.title(),
                [dict(window=w["summary"]["start"], **r) for w in self.windows for r in w[key]],
            )
        write_atomic(target, book.save)
