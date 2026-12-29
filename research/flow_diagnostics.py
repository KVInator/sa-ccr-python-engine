"""Statistical diagnostics for the transaction-size validation study."""

import numpy as np
import pandas as pd
from scipy.stats import ks_2samp, wasserstein_distance

from research.market_sample import summarise
from saccr.analytics.market import simulate

SEED = 20261211
MODELS = ("Conditional", "Empirical", "Recent", "Platform", "Lognormal")


def distance(fit, observed, edges):
    """PSI uses the same fit cutoffs for all candidate distributions."""

    def shares(x):
        counts = np.bincount(np.searchsorted(edges, x), minlength=len(edges) + 1) + 0.5
        return counts / counts.sum()

    a, b = shares(fit), shares(observed)
    return dict(
        psi=float(((a - b) * np.log(a / b)).sum()),
        ks=float(ks_2samp(fit, observed, method="asymp").statistic),
        wasserstein=float(wasserstein_distance(np.log(fit), np.log(observed))),
        median=float(np.median(fit)),
        gap=float(np.median(fit) / np.median(observed) - 1),
    )


def draws(train: pd.DataFrame, days: list[str], frozen=None):
    """Fit model candidates using training observations only."""
    sample = train.usd.to_numpy()
    groups = {k: g[["years", "usd"]].to_numpy() for k, g in train.groupby("currency", sort=False)}
    fit = frozen or summarise(groups, True)
    n = 4096
    rng = np.random.default_rng(SEED)
    u = rng.random(n)
    log = np.log(sample)
    recent = train[train.day.isin(days[-5:])].usd.to_numpy()
    counts = train.loc[train.day.isin(days[-5:]), "platform"].value_counts()
    weights = train.platform.map(counts).fillna(0) / train.groupby("platform").usd.transform("size")
    return {
        "Platform": rng.choice(sample, n, p=(weights / weights.sum()).to_numpy()),
        "Conditional": np.array([x[2] for x in simulate(fit, f"{SEED}/fx", n)]),
        "Empirical": np.sort(sample)[(u * len(sample)).astype(int)],
        "Recent": np.sort(recent)[(u * len(recent)).astype(int)],
        "Lognormal": rng.lognormal(log.mean(), log.std(), n),
    }


def bootstrap(train, test, reps=500):
    """Resample whole reporting days independently in each window."""
    rng = np.random.default_rng(SEED)

    def medians(frame):
        blocks = [g.usd.to_numpy() for _, g in frame.groupby("day")]
        return np.array(
            [
                np.median(np.concatenate([blocks[i] for i in indices]))
                for indices in rng.integers(len(blocks), size=(reps, len(blocks)))
            ]
        )

    change = medians(test) / medians(train) - 1
    return np.quantile(change, [0.025, 0.975]).tolist()


def composition(train, test, field, minimum=1):
    groups = train.groupby(field)
    counts = test[field].value_counts()
    weights = train[field].map(counts).fillna(0) / groups.usd.transform("size")
    weights = weights.where(groups.usd.transform("size") >= minimum, 0.0)
    order = np.argsort(train.usd.to_numpy())
    cum = np.cumsum(weights.to_numpy()[order])
    if cum[-1] <= 0:
        raise ValueError("No common strata")
    index = order[np.searchsorted(cum, cum[-1] / 2)]
    return dict(
        dimension=field,
        minimum=minimum,
        fit=float(train.usd.median()),
        reweighted=float(train.usd.iloc[index]),
        holdout=float(test.usd.median()),
        covered=int(round(cum[-1])),
        total=len(test),
    )


def strata(train, test, field):
    for k in sorted(set(train[field]) | set(test[field])):
        a = train.loc[train[field] == k, "usd"]
        b = test.loc[test[field] == k, "usd"]
        yield dict(
            dimension=field,
            group=k,
            fit=len(a),
            holdout=len(b),
            fit_share=len(a) / len(train),
            holdout_share=len(b) / len(test),
            fit_median=float(a.median()) if len(a) >= 20 else None,
            holdout_median=float(b.median()) if len(b) >= 20 else None,
        )


def bounds(values, missing):
    """Median extremes if all flagged exclusions had negligible or unbounded size."""
    x = np.sort(values)
    if missing >= len(x):
        return 0.0, None
    return [float(np.median(np.r_[x, np.full(missing, v)])) for v in (0.0, np.inf)]


def shape(name, values):
    edges = np.arange(2.1, 11, 0.2)
    counts = np.histogram(np.log10(values), bins=np.r_[-np.inf, edges, np.inf])[0]
    for i, (mass, cdf) in enumerate(zip(counts / counts.sum(), counts.cumsum() / counts.sum())):
        yield dict(series=name, log_usd=round(2.0 + 0.2 * i, 1), share=float(mass), cdf=float(cdf))
