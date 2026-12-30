"""Matched forward contracts and correlated daily economic exposure scenarios."""

from datetime import date
from math import exp, expm1

import numpy as np

from saccr import SaccrEngine
from saccr.analytics.market import snapshot
from saccr.core.domain import FxSnapshot, Margin, NettingTerms, Portfolio, Trade

THRESHOLD = 50_000
MIN_TRANSFER = 25_000
GAP_DAYS = 10
RATE = 0.035
N = 10_000_000
DAYS = 250
CASES = ("Gross", "Netted", "Daily VM", "10d gap")
MEAN_REVERSION = 0.15
SPREAD_SPEED = 0.6


def matched_book(case: str) -> Portfolio:
    if case not in CASES:
        raise ValueError(case)
    trades = []
    terms = {}
    for name, direction, fields in [
        ("irs", "pay_fixed", dict(start_years=2, end_years=3, notional=N)),
        (
            "fx_forward",
            "long_first",
            dict(notional=N, currency_2="USD", notional_2=N * 1.1 * exp(0.03)),
        ),
        ("equity_forward", "long", dict(reference="Stock", quantity=N / 100, unit_price=100)),
        (
            "cds",
            "buy_protection",
            dict(start_years=2, end_years=3, notional=N, reference="Issuer", credit_grade="BBB"),
        ),
    ]:
        key = name if case == "Gross" else "CSA"
        trades.append(
            Trade(
                name,
                "Dealer",
                key,
                name,
                direction,
                0.0,
                3 if name in ("irs", "cds") else 2,
                "EUR" if name == "fx_forward" else "USD",
                **fields,
            )
        )
        margin = (
            dict(margin=Margin.TWO_WAY, threshold=THRESHOLD, minimum_transfer=MIN_TRANSFER)
            if case in CASES[2:]
            else {}
        )
        terms[key] = NettingTerms("Dealer", key, True, **margin)
    return Portfolio(
        FxSnapshot(date(2026, 1, 2), "USD", {"USD": 1, "EUR": 1.1}),
        tuple(trades),
        tuple(terms.values()),
    )


def benchmark(case: str) -> dict[str, float]:
    sets = SaccrEngine().calculate(matched_book(case))
    return dict(
        rc=sum(r.exposure.replacement_cost for r in sets),
        supervisory_pfe=sum(r.exposure.pfe for r in sets),
        ead=sum(r.ead for r in sets),
    )


def variance(speed: float, t: float) -> float:
    return -expm1(-2 * speed * t) / (2 * speed)


def loading(t: float) -> float:
    return -expm1(-MEAN_REVERSION * t) / MEAN_REVERSION


def bond(x, t, maturity, sigma):
    """One-factor Hull-White discount conditional on the centred OU state."""
    b = loading(maturity - t)
    return np.exp(
        -RATE * (maturity - t)
        - b * (x + 0.5 * sigma**2 * loading(t) ** 2)
        - 0.5 * b * b * sigma**2 * variance(MEAN_REVERSION, t)
    )


def marks(state, t, sigma):
    x, fx, stock, spread = state
    p = bond(x, t, 2, sigma)
    q = bond(x, t, 3, sigma)
    swap = N * (p - exp(RATE) * q)
    currency = N * 1.1 * (fx * exp(-0.02 * (2 - t)) - exp(0.03) * p)
    equity = N * (stock * exp(-0.015 * (2 - t)) - exp(0.04) * p)
    survival = np.exp(-spread / 0.6 * (2 - t))
    credit = (
        N
        * q
        * survival
        * (0.6 * (1 - np.exp(-spread / 0.6)) - 0.6 * expm1(0.02) * np.exp(-spread / 0.6))
    )
    return swap, currency, equity, credit


def settle(value: np.ndarray, cash: np.ndarray) -> np.ndarray:
    target = np.sign(value) * np.maximum(np.abs(value) - THRESHOLD, 0)
    return np.where(np.abs(target - cash) >= MIN_TRANSFER, target, cash)


def paths(count: int, seed: int, independent=False):
    fit = snapshot("exposure_fit.json")
    sigma = np.array(fit["sigma"])
    chol = np.linalg.cholesky(np.eye(4) if independent else fit["correlation"])
    rng = np.random.default_rng(seed)
    dt = 1 / DAYS
    speed = np.array([MEAN_REVERSION, 0, 0, SPREAD_SPEED])
    decay = np.exp(-speed * dt)
    scale = sigma * np.sqrt([variance(speed[0], dt), dt, dt, variance(speed[3], dt)])
    state = np.zeros((4, count))
    cash = np.zeros(count)
    history = [cash] * GAP_DAYS
    for day in range(1, DAYS + 1):
        z = chol @ rng.standard_normal((4, count))
        state *= decay[:, None]
        state += scale[:, None] * z
        t = day / DAYS
        spot = np.exp(state[1:3] - 0.5 * t * sigma[1:3, None] ** 2)
        trades = marks((state[0], spot[0], spot[1], 0.012 * np.exp(state[3])), t, sigma[0])
        net = sum(trades)
        lag = history[(day - 1) % GAP_DAYS]
        cash = settle(net, cash)
        history[(day - 1) % GAP_DAYS] = cash
        yield (
            day,
            (
                sum(np.maximum(x, 0) for x in trades),
                np.maximum(net, 0),
                np.maximum(net - cash, 0),
                np.maximum(net - lag, 0),
            ),
            trades,
        )
