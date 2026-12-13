"""Independent numerical reconstruction of the fixed instrument study from CSV."""

import argparse
import csv
import hashlib
import json
from math import exp, sqrt
from pathlib import Path

import QuantLib as ql
from scipy.integrate import quad


def read(root: Path, name: str) -> list[dict[str, str]]:
    with (root / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def reference(trade: dict, intervals: list[dict], dates: list[float], step: float) -> dict:
    """USD, zero mark, unmargined, one trade per set and maturities of at least a year."""
    product = trade["product"]
    if (
        trade["currency"] != "USD"
        or float(trade["market_value"]) != 0
        or float(trade["maturity_years"]) < 1
        or trade["direction"] not in {"pay_fixed", "buy_protection", "buy"}
    ):
        raise ValueError("Outside the standalone study")
    factor = {
        "irs": 0.005,
        "cds": 0.0054,
        "swaption": 0.005,
        "equity_option": 0.32,
        "digital_asset_option": 0.32,
    }[product]
    if product == "cds" and trade["credit_grade"] != "BBB":
        raise ValueError("Expected BBB")
    result = {}
    if product in ("irs", "cds", "swaption"):
        start = min(dates) if dates else float(trade["start_years"])
        end = float(trade["end_years"])
        duration = quad(lambda x: exp(-x / 20), start, end)[0]
        if intervals:
            # All fixture cash flows reset on whole years. Sample each year at its midpoint.
            samples = [
                float(r["notional"])
                for year in range(int(start), int(end))
                for r in intervals
                if float(r["start_years"]) <= year + 0.5 < float(r["end_years"])
            ]
            if len(samples) != end - start:
                raise ValueError("Expected complete annual coverage")
            principal = sum(samples) / len(samples)
        else:
            principal = float(trade["notional"])
        result["principal"] = principal
        adjusted = principal * duration
    else:
        adjusted = float(trade["quantity"]) * float(trade["unit_price"])
    effective = adjusted
    if trade["option_type"]:
        expiry = max(dates) if dates else float(trade["expiry_years"])
        stddev = (0.5 if product == "swaption" else 1.2) * sqrt(expiry)
        fwd = float(trade["underlying"])
        strike = float(trade["strike"])
        call = trade["option_type"] == "call"
        direction = ql.Option.Call if call else ql.Option.Put

        def slope(k: float) -> float:
            def price(scale: float) -> float:
                return ql.blackFormula(direction, k, fwd * scale, stddev)

            return (price(1 + step) - price(1 - step)) / (2 * step * fwd)

        delta = slope(strike)
        if product == "digital_asset_option":
            # Signed derivative of the price of a vanilla plus a ten-unit collar.
            slope_sum = delta + 10 * (slope(0.95 * strike) - slope(1.05 * strike))
            effective = adjusted * slope_sum * (1 if call else -1)
        else:
            result["delta"] = delta
            effective = adjusted * delta
    addon = abs(effective) * factor
    return dict(result, effective=effective, addon=addon, ead=1.4 * addon)


def capture(root: Path) -> dict:
    trades = read(root, "trades.csv")
    terms = read(root, "netting_sets.csv")
    if (
        len(trades) != 15
        or len({t["netting_set_id"] for t in trades}) != 15
        or any(t["margin"] != "none" or float(t["vm"]) or float(t["nica"]) for t in terms)
    ):
        raise ValueError("Requires the original 15 isolated instrument cases")
    periods = read(root, "notional_periods.csv")
    exercise = read(root, "exercise_dates.csv")
    cases = {}
    for t in trades:
        key = t["trade_id"]
        intervals = [r for r in periods if r["trade_id"] == key]
        dates = [float(r["exercise_years"]) for r in exercise if r["trade_id"] == key]
        cases[key] = [reference(t, intervals, dates, h) for h in (2e-5, 1e-5)]
    hashes = {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest()
        for f in sorted(root.iterdir())
        if f.suffix in {".csv", ".json"}
    }
    return dict(quantlib=ql.__version__, inputs=hashes, cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(
        json.dumps(capture(args.directory), indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
