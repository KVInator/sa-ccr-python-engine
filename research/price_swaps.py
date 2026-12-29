"""Produce EUR swap marks in QuantLib, checking each against discounted cash flows."""

import argparse
import json
from math import exp, fsum
from pathlib import Path

import QuantLib as ql

from saccr.analytics.marks import AS_OF, CURVES, contracts, fingerprint


def price(row, curve, rate):
    start, end = [ql.DateParser.parseISO(row[k]) for k in ("start", "end")]
    cal = ql.NullCalendar()

    def schedule(months):
        return ql.Schedule(
            start,
            end,
            ql.Period(months, ql.Months),
            cal,
            ql.Unadjusted,
            ql.Unadjusted,
            ql.DateGeneration.Forward,
            False,
        )

    fixed = schedule(12)
    index = ql.IborIndex(
        "SyntheticEUR",
        ql.Period(6, ql.Months),
        0,
        ql.EURCurrency(),
        cal,
        ql.Unadjusted,
        False,
        ql.Actual360(),
        curve,
    )
    payer = row["direction"] == "pay_fixed"
    swap = ql.VanillaSwap(
        ql.VanillaSwap.Payer if payer else ql.VanillaSwap.Receiver,
        row["notional"],
        fixed,
        row["coupon"],
        ql.Actual365Fixed(),
        schedule(6),
        index,
        0.0,
        ql.Actual360(),
    )
    swap.setPricingEngine(ql.DiscountingSwapEngine(curve))

    def df(day):
        return exp(-rate * (day.to_date() - AS_OF).days / 365)

    annuity = fsum((b - a) / 365 * df(b) for a, b in zip(list(fixed), list(fixed)[1:]))
    check = (1 if payer else -1) * row["notional"] * (df(start) - df(end) - row["coupon"] * annuity)
    value = swap.NPV()
    if abs(value - check) > 1e-5:
        raise ValueError(row["trade_id"])
    return dict(trade_id=row["trade_id"], npv=value, discount_check=check)


def capture():
    today = ql.DateParser.parseISO(str(AS_OF))
    scenarios = []
    with ql.SavedSettings():
        ql.Settings.instance().evaluationDate = today
        for rate in CURVES:
            curve = ql.YieldTermStructureHandle(ql.FlatForward(today, rate, ql.Actual365Fixed()))
            scenarios.append(
                dict(
                    rate=rate,
                    as_of=str(AS_OF),
                    currency="EUR",
                    contracts=fingerprint(),
                    marks=[price(c, curve, rate) for c in contracts()],
                )
            )
    return dict(quantlib=ql.__version__, scenarios=scenarios)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(capture(), indent=2, allow_nan=False) + "\n")
