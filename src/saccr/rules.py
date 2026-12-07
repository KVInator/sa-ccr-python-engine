"""Basel CRE52 supervisory parameters and scalar calculations."""

from math import erfc, exp, expm1, log, sqrt
from types import MappingProxyType

ALPHA = 1.4
MULTIPLIER_FLOOR = 0.05
BUSINESS_DAYS_IN_YEAR = 250
SHORT_HORIZON = 10 / BUSINESS_DAYS_IN_YEAR
RATE_FACTOR = 0.005
FX_FACTOR = 0.04
BASIS_MULTIPLIER = 0.5
VOLATILITY_MULTIPLIER = 5.0

CREDIT_FACTORS = MappingProxyType(
    {
        "AAA": 0.0038,
        "AA": 0.0038,
        "A": 0.0042,
        "BBB": 0.0054,
        "BB": 0.0106,
        "B": 0.0160,
        "CCC": 0.0600,
        "IG": 0.0038,
        "SG": 0.0106,
    }
)


def supervisory_duration(start: float, end: float) -> float:
    """Apply the CRE52.34 duration floor independently of the maturity factor."""
    duration = exp(-0.05 * start) * -expm1(-0.05 * (end - start)) / 0.05
    return max(duration, SHORT_HORIZON)


def maturity_factor(maturity: float, mpor_days: int | None) -> float:
    if mpor_days is None:
        return sqrt(max(SHORT_HORIZON, min(maturity, 1.0)))
    return 1.5 * sqrt(mpor_days / BUSINESS_DAYS_IN_YEAR)


def option_delta(
    *, call: bool, bought: bool, price: float, strike: float, expiry: float, volatility: float
) -> float:
    """Signed supervisory delta for finite, positive shifted price and strike."""
    option_sign = 1 if call else -1
    position_sign = 1 if bought else -1
    if expiry == 0:
        moneyness = option_sign * (price - strike)
        probability = 1.0 if moneyness > 0 else (0.5 if moneyness == 0 else 0.0)
    else:
        scale = volatility * sqrt(expiry)
        d1 = (log(price) - log(strike)) / scale + 0.5 * scale
        probability = 0.5 * erfc(-option_sign * d1 / sqrt(2))
    return position_sign * option_sign * probability


def tranche_delta(attachment: float, detachment: float, bought_protection: bool) -> float:
    magnitude = 15.0 / ((1 + 14 * attachment) * (1 + 14 * detachment))
    return magnitude if bought_protection else -magnitude


def multiplier(unsecured_value: float, addon: float) -> float:
    if unsecured_value >= 0 or addon == 0:
        return 1.0
    scale = 2.0 * (1.0 - MULTIPLIER_FLOOR)
    return MULTIPLIER_FLOOR + (1.0 - MULTIPLIER_FLOOR) * exp(unsecured_value / addon / scale)
