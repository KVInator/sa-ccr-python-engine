"""Dated USD valuation fixtures. Rates are continuously compounded in decimal units."""

from dataclasses import dataclass
from math import exp, log, sqrt
from statistics import NormalDist

from saccr.core.domain import OptionPeriod, Trade

NORMAL = NormalDist()
N = 10_000_000
FACTORS = ("Parallel", "Twist", "FX", "Equity", "Oil", "Volatility", "Credit")


@dataclass(frozen=True)
class Market:
    parallel: float = 0
    twist: float = 0
    fx: float = 1.1
    equity: float = 100
    oil: float = 70
    volatility: float = 0.2
    spread: float = 0.012

    def discount(self, t: float, basis: float = 0) -> float:
        return exp(-t * (0.035 + self.parallel + self.twist * (t - 1) + basis))

    @classmethod
    def scenario(cls, active, scale=1.0):
        return cls(
            *(
                x + scale * dx * (key in active)
                for key, x, dx in zip(
                    FACTORS,
                    (0, 0, 1.1, 100, 70, 0.2, 0.012),
                    (0.005, 0.003, -0.055, 8, -7, 0.05, 0.006),
                    strict=True,
                )
            )
        )


def option(f: float, k: float, sd: float, sign: int = 1, normal: bool = False) -> float:
    """Undiscounted option, with absolute standard deviation for normal quotes."""
    if sd == 0:
        return max(sign * (f - k), 0)
    if normal:
        d = sign * (f - k) / sd
        return sd * (d * NORMAL.cdf(d) + NORMAL.pdf(d))
    d = log(f / k) / sd + sd / 2
    return sign * (f * NORMAL.cdf(sign * d) - k * NORMAL.cdf(sign * (d - sd)))


def price(name: str, book: str, m: Market, elapsed: float) -> tuple[Trade, list[OptionPeriod]]:
    """Build a live trade and its optional schedule from fixed contract dates."""
    t = (2 / 365 if name == "Runoff" else 2) - elapsed
    s = 0.5 - elapsed
    df = m.discount
    periods = []
    product = name
    direction = "buy"
    fields = {}
    currency = "USD"
    if name in ("irs", "ois", "fra", "cap", "floor", "swaption"):
        basis = 0 if name == "ois" else 0.002
        ends = [s + 0.5 * i for i in range(1, 4)]
        ends[-1] = t
        forwards = [(df(u - 0.5, basis) / df(u, basis) - 1) * 2 for u in ends]
        weights = [0.5 * df(u) for u in ends]
        annuity = sum(weights)
        rate = sum(w * f for w, f in zip(weights, forwards, strict=True)) / annuity
        strike = 0.038
        fields = dict(notional=N, start_years=s, end_years=t)
        value = N * annuity * (rate - strike)
        if name in ("irs", "ois", "fra"):
            direction = "pay_fixed"
            if name == "ois":
                product = "irs"
            if name == "fra":
                t = s
                fields["end_years"] = ends[0]
                value = N * df(s) * 0.5 * (forwards[0] - strike) / (1 + 0.5 * forwards[0])
        elif name == "swaption":
            fields.update(
                option_type="call",
                expiry_years=s,
                underlying=rate,
                strike=strike,
                settlement="physical",
            )
            value = N * annuity * option(rate, strike, m.volatility * sqrt(s))
        else:
            fields = {}
            value = 0
            for u, f, w in zip(ends, forwards, weights, strict=True):
                periods.append(
                    OptionPeriod(name, periods[-1].end_years if periods else s, u, u, N, f, strike)
                )
                value += (
                    N
                    * w
                    * option(
                        f,
                        strike,
                        0.05 * m.volatility * sqrt(u - 0.5),
                        1 if name == "cap" else -1,
                        True,
                    )
                )
    elif name in ("cds", "cds_index"):
        direction = "buy_protection"
        fields = dict(
            notional=N,
            start_years=0,
            end_years=t,
            reference=name,
            credit_grade="BBB" if name == "cds" else "IG",
        )
        hazard = m.spread / 0.6
        value = 0
        for i in range(1, 9):
            u = i / 4 - elapsed
            a = max(0, u - 0.25)
            survival = exp(-hazard * u)
            value += N * df(u) * (0.6 * (exp(-hazard * a) - survival) - 0.25 * 0.012 * survival)
    else:
        if name.startswith("fx") or name == "Runoff":
            currency = "EUR"
            spot, k, carry = m.fx, 1.12, 0.02
            fields = dict(notional=N, currency_2="USD", notional_2=N * k)
            units = N
            direction = "long_first"
            if name == "Runoff":
                product = "fx_forward"
        else:
            equity = name.startswith("equity")
            spot, k, carry = (m.equity, 102, 0.015) if equity else (m.oil, 72, -0.01)
            units = N / (100 if equity else 70)
            fields = dict(quantity=units, unit_price=spot, reference="Stock" if equity else "Oil")
            if not equity:
                fields["commodity_group"] = "energy"
            direction = "long"
        forward = spot * exp(-carry * t) / df(t)
        value = units * df(t) * (forward - k)
        if name.endswith("_option"):
            direction = "buy"
            fields.update(option_type="call", underlying=spot, strike=k, expiry_years=t)
            value = units * df(t) * option(forward, k, m.volatility * sqrt(t))
    return Trade(name, book[0], book, product, direction, value, t, currency, **fields), periods
