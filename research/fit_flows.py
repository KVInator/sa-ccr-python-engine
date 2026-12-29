"""Rebuild out-of-time validation evidence from DTCC archives."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from research.flow_diagnostics import (
    MODELS,
    SEED,
    bootstrap,
    bounds,
    composition,
    distance,
    draws,
    shape,
    strata,
)
from research.flow_history import history
from saccr.analytics.market import LABELS, snapshot


class Evaluation:
    def __init__(self, ledger, frame):
        self.ledger = ledger
        self.frame = frame
        self.days = sorted({r["day"] for r in ledger})
        self.results = dict(
            archives=ledger,
            seed=SEED,
            rolling=[],
            scores=[],
            distributions=[],
            quantiles=[],
            sensitivity=[],
            daily=[],
        )

    def window(self, label, start, length):
        train_days = self.days[start - 20 : start]
        target = self.days[start : start + length]
        if len(train_days) != 20 or len(target) != length or train_days[-1] >= target[0]:
            raise ValueError("Invalid calendar split")
        for family, subset in self.frame.groupby("family"):
            train = subset[subset.day.isin(train_days)]
            test = subset[subset.day.isin(target)]
            if train.empty or test.empty:
                raise ValueError(f"Empty {family} in {target[0]}")
            observed = test.usd.to_numpy()
            edges = np.unique(np.quantile(train.usd, np.arange(1, 10) / 10))
            common = dict(
                period=label,
                start=train_days[0],
                through=train_days[-1],
                first=target[0],
                last=target[-1],
                fit=len(train),
                holdout=len(test),
                observed=float(np.median(observed)),
            )
            self.results["rolling"].append(
                dict(
                    **common,
                    family=LABELS[family],
                    **distance(train.usd.to_numpy(), observed, edges),
                )
            )
            if family != "fx":
                continue
            frozen = snapshot("market.json")["fit"]["fx"] if label == "Replay" else None
            samples = draws(train, train_days, frozen)
            for name, values in samples.items():
                self.results["scores"].append(
                    dict(**common, model=name, **distance(values, observed, edges))
                )
            if label == "Development":
                continue
            for name, values in {"Observed": observed, **samples}.items():
                self.results["distributions"].extend(
                    dict(period=label, **r) for r in shape(name, values)
                )
                p = (np.arange(100) + 0.5) / 100
                for rank, v in enumerate(np.quantile(values, p)):
                    self.results["quantiles"].append(
                        dict(period=label, series=name, percentile=float(p[rank]), usd=float(v))
                    )
            if label == "Replay":
                self.replay(train, test)

    def replay(self, train, test):
        self.results["interval"] = bootstrap(train, test)
        self.results["mix"] = [
            composition(train, test, field, n)
            for field in ("currency", "platform")
            for n in (1, 20)
        ]
        self.results["groups"] = [
            row for field in ("currency", "platform") for row in strata(train, test, field)
        ]
        for label, frame in (("Fit", train), ("Holdout", test)):
            rows = [r for r in self.ledger if r["asset"] == "FOREX" and r["day"] in set(frame.day)]
            capped = sum(r["capped_notional"] for r in rows)
            missing = sum(r["invalid_or_missing_notional_or_expiry"] for r in rows)
            for kind, n in (("Capped", capped), ("Capped + invalid", capped + missing)):
                lo, hi = bounds(frame.usd, n)
                self.results["sensitivity"].append(
                    dict(
                        window=label,
                        scope=kind,
                        excluded=n,
                        low=lo,
                        median=float(frame.usd.median()),
                        high=hi,
                    )
                )

    def run(self):
        for i in range(20, self.days.index("2026-11-30"), 5):
            self.window("Development", i, 5)
        scores = pd.DataFrame(self.results["scores"])
        ranks = scores.groupby("model").wasserstein.mean()
        self.results["selected"] = str(ranks.drop("Conditional").idxmin())
        self.results["ranking"] = [
            dict(
                model=m,
                mean=float(ranks[m]),
                wins=int(
                    (
                        scores[scores.model == m].wasserstein.to_numpy()
                        < scores[scores.model == "Conditional"].wasserstein.to_numpy()
                    ).sum()
                ),
            )
            for m in MODELS
        ]
        self.window("Replay", self.days.index("2026-11-30"), 10)
        self.window("Retest", self.days.index("2026-12-14"), 2)
        for family, sample in self.frame.groupby("family"):
            daily = sample.groupby("day").usd.agg(["size", "median"]).reindex(self.days)
            for day, count, median in daily.fillna({"size": 0}).itertuples():
                self.results["daily"].append(
                    dict(
                        day=day,
                        family=LABELS[family],
                        count=int(count),
                        median=float(median) if count else None,
                    )
                )
        return self.results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("scratch/raw"))
    parser.add_argument("--output", type=Path, default=Path("scratch/flow_validation.json"))
    args = parser.parse_args()
    evidence = Evaluation(*history(args.folder)).run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, allow_nan=False, indent=2) + "\n")
