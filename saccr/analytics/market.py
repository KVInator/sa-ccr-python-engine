"""Out-of-time diagnostics for public transaction flows."""

import json
from bisect import bisect_left
from collections import Counter
from importlib.resources import files
from math import ceil
from random import Random

FLOW_SEED = 20261211
PROBS = (0.01, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99)
BANDS = ("0–3m", "3m–1y", "1–5y", "5–10y", "10–100y")

LABELS = {
    "credit_single": "CFTC single-name CDS",
    "sec_single": "SEC single-name CDS",
    "credit_index": "Index CDS",
    "rates": "Rates swaps",
    "commodity": "Commodities",
    "equity": "Equity swaps",
    "fx": "FX forwards",
}


def snapshot(name):
    return json.loads(files("saccr").joinpath("data", name).read_text(encoding="utf8"))


def interpolate(knots, u, log_scale=False):
    if u <= PROBS[0]:
        return knots[0]
    if u >= PROBS[-1]:
        return knots[-1]
    i = bisect_left(PROBS, u)
    a, b = knots[i - 1 : i + 1]
    weight = (u - PROBS[i - 1]) / (PROBS[i] - PROBS[i - 1])
    return a * (b / a) ** weight if log_scale else a + weight * (b - a)


def simulate(fit, seed, size):
    rng = Random(seed)
    cells = fit["cells"]
    for cell in rng.choices(cells, weights=[c["n"] for c in cells], k=size):
        years, amount = cell["knots"]
        yield (
            cell["currency"],
            interpolate(years, rng.random()),
            interpolate(amount, rng.random(), True),
        )


def empirical(sample):
    currency, years, amount = zip(*sample)

    def knots(values):
        v = sorted(values)
        return [
            v[int(p * (len(v) - 1))]
            + (p * (len(v) - 1) % 1) * (v[ceil(p * (len(v) - 1))] - v[int(p * (len(v) - 1))])
            for p in PROBS
        ]

    return dict(
        count=len(sample),
        currency=Counter(currency),
        tenor=Counter(BANDS[bisect_left((0.25, 1, 5, 10), y)] for y in years),
        knots=[knots(years), knots(amount)],
    )


class FlowStudy:
    def __init__(self, seed: int = FLOW_SEED, size: int = 4096) -> None:
        self.data = snapshot("market.json")
        self.seed = seed
        self.size = size
        self.rows = []
        self.coverage = []
        self.quantiles = []
        for key, label in LABELS.items():
            fit = self.data["fit"][key]
            hold = self.data["holdout"][key]
            generated = empirical(list(simulate(fit, f"{seed}/{key}", size)))
            samples = dict(fit=fit, holdout=hold, generated=generated)
            result = dict(family=label, **{k: v["count"] for k, v in samples.items()})
            for field in ("currency", "tenor"):
                categories = (
                    BANDS if field == "tenor" else sorted(set(fit[field]) | set(hold[field]))
                )
                gaps = []
                for category in categories:
                    counts = {k: v[field].get(category, 0) for k, v in samples.items()}
                    shares = {k + "_share": n / result[k] for k, n in counts.items()}
                    self.coverage.append(
                        dict(family=label, dimension=field, category=category, **counts, **shares)
                    )
                    gaps.append(abs(shares["generated_share"] - shares["holdout_share"]))
                result[field + "_tv"] = sum(gaps) / 2
            for i, measure in enumerate(("Years", "USD")):
                for j, p in enumerate(PROBS):
                    values = {k: v["knots"][i][j] for k, v in samples.items()}
                    gap = values["generated"] / values["holdout"] - 1
                    self.quantiles.append(
                        dict(
                            family=label,
                            measure=measure,
                            percentile=int(100 * p),
                            **values,
                            gap=gap,
                        )
                    )
                    if measure == "USD" and p == 0.5:
                        result.update(
                            median_gap=gap,
                            observed_usd=values["holdout"],
                            generated_usd=values["generated"],
                        )
            self.rows.append(result)

    def reports(self):
        sources = self.data["reports"]
        reasons = sorted({k for r in sources for k in r["excluded"]})
        return [
            {k: v for k, v in row.items() if k != "excluded"}
            | {k: row["excluded"].get(k, 0) for k in reasons}
            for row in sources
        ]
