"""Collect six months of FX and credit messages with daily exclusion ledgers."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from research.market_sample import extract, obtain, reports
from saccr.analytics.market import snapshot

FIRST = date(2026, 6, 15)
LAST = date(2026, 12, 15)


def history(folder: Path, last=LAST):
    cache = folder / "history-v1"
    cache.mkdir(parents=True, exist_ok=True)
    base = snapshot("market.json")
    known = {r["file"]: r["sha256"] for r in base["reports"]}

    def process(spec):
        day, asset, name, url = spec
        row = extract(
            obtain(folder, name, url), day, asset, base["fx"], cache, platform=asset == "FOREX"
        )
        if row["sha256"] != known.get(name, row["sha256"]):
            raise ValueError(f"Archive changed since v1.2: {name}")
        groups = []
        with np.load(row.pop("cache")) as data:
            for key in data.files:
                if key == "metadata":
                    continue
                family, ccy, *venue = key.split("|")
                groups.append(
                    pd.DataFrame(data[key], columns=["years", "usd"]).assign(
                        day=str(day),
                        family=family,
                        currency=ccy,
                        platform=venue[0] if venue else "",
                    )
                )
        return dict(day=str(day), asset=asset, **row), groups

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(process, reports(FIRST, last, ("FOREX", "CREDITS", "SEC"))))
    reasons = sorted({k for row, _ in results for k in row["excluded"]})
    ledger = []
    for row, _ in results:
        counts = row.pop("excluded")
        ledger.append(row | {k: counts.get(k, 0) for k in reasons})
    sample = pd.concat([group for _, groups in results for group in groups], ignore_index=True)
    if len(sample) != sum(row["retained"] for row in ledger):
        raise ValueError("Daily archive counts do not reconcile")
    return ledger, sample
