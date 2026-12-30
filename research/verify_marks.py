"""Independent endpoint marks via discounted legs and Gaussian payoff quadrature."""

from math import exp, log, pi, sqrt

from scipy.integrate import quad


def reference(close: bool):
    age = 4 / 365 if close else 0
    r, b, v, h = (0.04, 0.003, 0.25, 0.03) if close else (0.035, 0, 0.2, 0.02)

    def d(t):
        return exp(-((r - b) * t + b * t * t))

    def call(f, k, s, normal=False, put=False):
        boundary = (k - f) / s if normal else log(k / f) / s + s / 2

        def integrand(z):
            x = f + s * z if normal else f * exp(s * z - s * s / 2)
            return abs(x - k) * exp(-z * z / 2) / sqrt(2 * pi)

        bounds = (-12, boundary) if put else (boundary, 12)
        return quad(integrand, *bounds, epsabs=1e-14)[0]

    results = {}
    t = 2 - age
    dates = [i / 2 - age for i in range(1, 5)]
    annuity = sum(map(d, dates[1:])) / 2
    floating = 0
    results["ois"] = d(dates[0]) - d(t) - 0.038 * annuity
    results["cap"] = results["floor"] = 0
    for a, u in zip(dates[:-1], dates[1:], strict=True):
        amount = d(a) * exp(0.001) - d(u)
        floating += amount
        f = 2 * amount / d(u)
        if a == dates[0]:
            results["fra"] = d(a) * (f - 0.038) / (2 + f)
        for key in ("cap", "floor"):
            results[key] += d(u) * call(f, 0.038, v * sqrt(a) / 20, True, key == "floor") / 2
    results["irs"] = floating - 0.038 * annuity
    results["swaption"] = annuity * call(floating / annuity, 0.038, v * sqrt(dates[0]))
    survival = 1
    cds = 0
    for i in range(1, 9):
        u = i / 4 - age
        prob = exp(-h * u)
        cds += d(u) * (0.6 * survival - 0.603 * prob)
        survival = prob
    results["cds"] = results["cds_index"] = cds
    for key, spot, k, q, base in [
        ("fx", 1.045 if close else 1.1, 1.12, 0.02, 1),
        ("equity", 108 if close else 100, 102, 0.015, 100),
        ("commodity", 63 if close else 70, 72, -0.01, 70),
    ]:
        prepaid = spot * exp(-q * t)
        results[key + "_forward"] = (prepaid - k * d(t)) / base
        if close or key != "commodity":
            results[key + "_option"] = call(prepaid, k * d(t), v * sqrt(t)) / base
    if not close:
        results["Runoff"] = 1.1 * exp(-0.02 * 2 / 365) - 1.12 * d(2 / 365)
    return {k: x * 1e7 for k, x in results.items()}
