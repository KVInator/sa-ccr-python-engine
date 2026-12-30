"""Time-averaged exposures and sampling diagnostics for matched path sets."""

from math import exp, sqrt
from statistics import NormalDist

import numpy as np

from saccr.analytics.market import snapshot
from saccr.analytics.simulation import (
    CASES,
    DAYS,
    GAP_DAYS,
    MEAN_REVERSION,
    MIN_TRANSFER,
    RATE,
    THRESHOLD,
    N,
    benchmark,
    loading,
    paths,
    variance,
)
from saccr.reporting.report import audit_workbook, write_atomic, write_sheet


def equity_reference(fit: dict, independent: bool = False) -> float:
    """One-year positive equity-forward mark as an exchange of two lognormals."""
    sr, _, se, _ = fit["sigma"]
    rho = 0 if independent else fit["correlation"][0][2]
    b = loading(1)
    pv = sr**2 * variance(MEAN_REVERSION, 1)
    dt = 1 / DAYS
    cov = (
        rho
        * se
        * sr
        * sqrt(dt * variance(MEAN_REVERSION, dt))
        * sum(exp(-MEAN_REVERSION * i * dt) for i in range(DAYS))
    )
    vol = sqrt(se**2 + b * b * pv + 2 * b * cov)
    asset = exp(-0.015)
    strike = exp(0.04 - RATE - 0.5 * b * sr**2 * loading(1) ** 2)
    d = np.log(asset / strike) / vol + vol / 2
    cdf = NormalDist().cdf
    return N * (asset * cdf(d) - strike * cdf(d - vol))


def mean_error(x: np.ndarray) -> float:
    return float(x.std(ddof=1) / sqrt(len(x)))


class Simulation:
    def __init__(self, count: int = 32768, seed: int = 150, independent: bool = False):
        if (
            type(seed) is not int
            or type(independent) is not bool
            or type(count) is not int
            or not 1024 <= count <= 131072
            or seed < 0
        ):
            raise ValueError("Use 1024 to 131072 paths and a nonnegative seed")
        self.fit = snapshot("exposure_fit.json")
        self.run = [
            dict(
                paths=count,
                seed=seed,
                days=DAYS,
                independent=independent,
                currency="USD",
                gap=GAP_DAYS,
                threshold=THRESHOLD,
                mta=MIN_TRANSFER,
                fit_start=self.fit["start"],
                fit_end=self.fit["end"],
            )
        ]
        self.profile = []
        self.summary = []
        self.convergence = []
        averages = np.zeros((4, count))
        running = np.zeros(4)
        effective = np.zeros(4)
        for day, exposures, trades in paths(count, seed, independent):
            x = np.asarray(exposures)
            averages += x / DAYS
            ee = x.mean(axis=1)
            running = np.maximum(running, ee)
            effective += running / DAYS
            if day % 5 == 0 or day == 1:
                q95, q99 = np.quantile(x, [0.95, 0.99], axis=1)
                for i, key in enumerate(CASES):
                    self.profile.append(
                        dict(
                            case=key,
                            day=day,
                            ee=ee[i],
                            effective_ee=running[i],
                            p95=q95[i],
                            p99=q99[i],
                            se=mean_error(x[i]),
                        )
                    )
        for i, key in enumerate(CASES):
            for size in (count // 4, count // 2, count):
                sample = averages[i, :size]
                self.convergence.append(
                    dict(
                        case=key,
                        paths=size,
                        epe=sample.mean(),
                        se=mean_error(sample),
                        p99=np.quantile(x[i, :size], 0.99),
                    )
                )
            self.summary.append(
                dict(
                    case=key,
                    epe=averages[i].mean(),
                    effective_epe=effective[i],
                    se=mean_error(averages[i]),
                    p95=q95[i],
                    p99=q99[i],
                    **benchmark(key),
                )
            )
        equity = np.maximum(trades[2], 0)
        ref = equity_reference(self.fit, independent)
        self.validation = [
            dict(
                reference=ref,
                estimate=equity.mean(),
                se=mean_error(equity),
                z=(equity.mean() - ref) / mean_error(equity),
            )
        ]
        self.benefits = []
        for label, left, right in [("Netting", 0, 1), ("Daily calls", 1, 2), ("Gap cost", 3, 2)]:
            difference = averages[left] - averages[right]
            self.benefits.append(
                dict(effect=label, usd=difference.mean(), se=mean_error(difference))
            )

    def write_audit(self, target):
        book = audit_workbook()
        for name in ("run", "summary", "profile", "benefits", "convergence", "validation"):
            write_sheet(book, name.title(), getattr(self, name))
        write_atomic(target, book.save)
