"""Summarise public DTCC cumulative reports using ECB snapshot FX rates."""

import argparse
import csv
import hashlib
import io
import json
import re
import zipfile
from collections import Counter, defaultdict
from datetime import date
from math import isfinite
from pathlib import Path
from urllib.parse import quote

DATASET = "D.USD+GBP+JPY+CAD+CHF+AUD.EUR.SP00.A"
ECB_API = "https://data-api.ecb.europa.eu/service/data/EXR"
CURRENCIES = {"USD", "EUR", "GBP", "JPY", "CAD", "CHF", "AUD"}
FILE_PATTERN = re.compile(
    r"CFTC_CUMULATIVE_(RATES|FOREX|CREDITS|EQUITIES|COMMODITIES)_(\d{4}_\d{2}_\d{2})\.zip"
)
QUANTILES = (0.10, 0.25, 0.50, 0.75, 0.90)
TENOR_BOUNDARIES = (0.25, 1.0, 5.0, 10.0, 100.0)


def quantiles(values: list[float], decimals: int) -> list[float]:
    ordered = sorted(values)
    results = []
    for p in QUANTILES:
        rank = (len(ordered) - 1) * p
        lo, hi = int(rank), min(int(rank) + 1, len(ordered) - 1)
        results.append(round(ordered[lo] + (rank - lo) * (ordered[hi] - ordered[lo]), decimals))
    return results


def ecb_snapshot(path: Path, as_of: date) -> tuple[dict[str, float], dict[str, float]]:
    per_eur = {"EUR": 1.0}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["TIME_PERIOD"] == as_of.isoformat() and row["CURRENCY"] in CURRENCIES:
                per_eur[row["CURRENCY"]] = float(row["OBS_VALUE"])
    if per_eur.keys() != CURRENCIES or not all(x > 0 and isfinite(x) for x in per_eur.values()):
        raise ValueError(f"Incomplete ECB snapshot for {as_of}")
    return per_eur, {c: per_eur["USD"] / x for c, x in sorted(per_eur.items())}


def family_for(asset: str, fisn: str) -> str | None:
    if asset == "SEC" and fisn in {"NA/CDS Corp SN", "NA/CDS Corp SN Sr", "NA/CDS Corp SN Sub"}:
        return "sec_single"
    if asset == "RATES" and fisn.startswith(("NA/Swap OIS ", "NA/Swap Fxd Flt ")):
        return "rates"
    if asset == "FOREX" and fisn.startswith("NA/Fwd ") and " NDF " not in fisn:
        return "fx"
    if asset == "CREDITS":
        return {"NA/CDS Corp SN": "credit_single", "NA/CDS Corp Idx": "credit_index"}.get(fisn)
    if asset == "EQUITIES" and fisn.startswith(
        ("NA/Swaps SStk ", "NA/Swaps Sgle Stk ", "NA/Swaps Idx ")
    ):
        return "equity"
    if asset == "COMMODITIES":
        return "commodity"
    return None


def observation(
    asset: str, row: dict[str, str], fx: dict[str, float], as_of: date, rejected: Counter
) -> tuple[str, float, float] | None:
    if row["Action type"] != "NEWT" or row["Event type"] != "TRAD":
        rejected["other_action_or_event"] += 1
        return None
    family = family_for(asset, row["UPI FISN"])
    if family is None:
        rejected["outside_proxy_families"] += 1
        return None
    if row["Notional currency-Leg 1"] not in fx or (
        family == "fx" and row["Notional currency-Leg 2"] not in fx
    ):
        rejected["currency_outside_snapshot"] += 1
        return None
    amount1 = row["Notional amount-Leg 1"]
    amount2 = row["Notional amount-Leg 2"] if family == "fx" else ""
    if amount1.endswith("+") or (family == "fx" and amount2.endswith("+")):
        rejected["capped_notional"] += 1
        return None
    try:
        maturity = (date.fromisoformat(row["Expiration Date"]) - as_of).days / 365.0
        notional = float(amount1.replace(",", "")) * fx[row["Notional currency-Leg 1"]]
        if family == "fx":
            leg2 = float(amount2.replace(",", "")) * fx[row["Notional currency-Leg 2"]]
            first, second = row["Notional currency-Leg 1"], row["Notional currency-Leg 2"]
            if leg2 <= 0 or not isfinite(leg2) or first == second:
                raise ValueError("invalid second FX leg")
            if first == "USD":
                notional = leg2
            elif second != "USD":
                notional = max(notional, leg2)
    except ValueError:
        rejected["invalid_or_missing_notional_or_expiry"] += 1
        return None
    if not (0 < maturity <= TENOR_BOUNDARIES[-1] and 0 < notional and isfinite(notional)):
        rejected["invalid_or_missing_notional_or_expiry"] += 1
        return None
    return family, maturity, notional


def calibrate(paths: list[Path], ecb: Path, as_of: date) -> dict:
    raw_ecb, fx = ecb_snapshot(ecb, as_of)
    by_family = defaultdict(lambda: defaultdict(list))
    metadata = []
    for path in sorted(paths):
        match = FILE_PATTERN.fullmatch(path.name)
        if not match:
            raise ValueError(f"Unexpected DTCC report filename {path.name}")
        asset = match[1]
        if date.fromisoformat(match[2].replace("_", "-")) > as_of:
            raise ValueError(f"DTCC report is later than the snapshot date: {path.name}")
        rejected = Counter()
        selected = 0
        with zipfile.ZipFile(path) as zipped:
            csv_files = [f for f in zipped.namelist() if f.lower().endswith(".csv")]
            if len(csv_files) != 1:
                raise ValueError(f"Expected one CSV in {path.name}")
            with zipped.open(csv_files[0]) as stream:
                for row in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig")):
                    obs = observation(asset, row, fx, as_of, rejected)
                    if obs is None:
                        continue
                    family, maturity, notional = obs
                    tenor_group = next(limit for limit in TENOR_BOUNDARIES if maturity <= limit)
                    by_family[family][tenor_group].append((maturity, notional))
                    selected += 1
        with path.open("rb") as stream:
            digest = hashlib.sha256()
            for block in iter(lambda: stream.read(1 << 20), b""):
                digest.update(block)
        metadata.append(
            {
                "file": path.name,
                "sha256": digest.hexdigest(),
                "records": selected + sum(rejected.values()),
                "retained": selected,
                "excluded": dict(sorted(rejected.items())),
            }
        )
    families = {}
    for family, groups in sorted(by_family.items()):
        families[family] = [
            {
                "max_tenor_years": upper,
                "count": len(values),
                "tenor_years": quantiles([v[0] for v in values], 5),
                "usd_notional": quantiles([v[1] for v in values], 2),
            }
            for upper, values in sorted(groups.items())
        ]
    if families.keys() != {"rates", "fx", "credit_single", "credit_index", "equity", "commodity"}:
        raise ValueError(f"Missing proxy families in DTCC reports: {sorted(families)}")
    stamp = as_of.isoformat()
    return {
        "as_of": stamp,
        "reporting_currency": "USD",
        "quantiles": QUANTILES,
        "sources": {
            "dtcc_dashboard": "https://pddata.dtcc.com/ppd/cftcdashboard",
            "dtcc_reports": metadata,
            "ecb_query": (
                f"{ECB_API}/{quote(DATASET, safe='.+')}?startPeriod={stamp}&endPeriod={stamp}"
                "&format=csvdata"
            ),
            "ecb_source_sha256": hashlib.sha256(ecb.read_bytes()).hexdigest(),
        },
        "ecb_currency_per_eur": raw_ecb,
        "reporting_per_currency": fx,
        "families": families,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--ecb", type=Path, required=True)
    parser.add_argument("--as-of", type=date.fromisoformat, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = calibrate(list(args.reports.glob("CFTC_CUMULATIVE_*.zip")), args.ecb, args.as_of)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
