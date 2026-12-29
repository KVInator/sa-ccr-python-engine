"""Reduce public DTCC daily archives to counts and conditional distribution knots."""

import argparse
import hashlib
import json
import time
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as csv

from research.calibrate_dtcc import TENOR_BOUNDARIES, ecb_snapshot, observation
from saccr.analytics.market import BANDS, PROBS

FIRST = date(2026, 11, 2)
LAST = date(2026, 12, 11)
SPLIT = date(2026, 11, 30)
FX_DAY = date(2026, 10, 30)
ECB = "https://data-api.ecb.europa.eu/service/data/EXR/D.USD+GBP+JPY+CAD+CHF+AUD.EUR.SP00.A?startPeriod=2026-10-30&endPeriod=2026-10-30&format=csvdata"
URL = "https://kgc0418-tdw-data-0.s3.amazonaws.com"
COLUMNS = [
    "Action type",
    "Event type",
    "UPI FISN",
    "Expiration Date",
    "Notional currency-Leg 1",
    "Notional amount-Leg 1",
    "Notional currency-Leg 2",
    "Notional amount-Leg 2",
]


def reports(
    first=FIRST, last=LAST, assets=("RATES", "FOREX", "CREDITS", "COMMODITIES", "EQUITIES", "SEC")
):
    for i in range((last - first).days + 1):
        day = first + timedelta(days=i)
        if day.weekday() >= 5:
            continue
        for asset in assets:
            reg, group = ("SEC", "CREDITS") if asset == "SEC" else ("CFTC", asset)
            name = f"{reg}_CUMULATIVE_{group}_{day:%Y_%m_%d}.zip"
            yield day, asset, name, f"{URL}/{reg.lower()}/eod/{name}"


def extract(path: Path, day: date, asset: str, fx: dict, cache: Path, *, platform=False) -> dict:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    key = hashlib.sha256(
        (
            digest
            + json.dumps(fx, sort_keys=True)
            + str(day)
            + asset
            + ("platform" if platform else "")
        ).encode()
    ).hexdigest()
    dest = cache / (key + ".npz")
    if dest.exists():
        with np.load(dest) as data:
            return json.loads(str(data["metadata"])) | {"cache": dest}
    counts = Counter()
    selected = defaultdict(list)
    total = 0

    def skip(row):
        counts["malformed_csv"] += 1
        return "skip"

    cols = COLUMNS if asset == "FOREX" else COLUMNS[:6]
    if platform:
        cols = cols + ["Platform identifier"]
    with zipfile.ZipFile(path) as z:
        (member,) = [f for f in z.namelist() if f.lower().endswith(".csv")]
        with z.open(member) as stream:
            batches = csv.open_csv(
                stream,
                read_options=csv.ReadOptions(block_size=8 << 20),
                parse_options=csv.ParseOptions(invalid_row_handler=skip),
                convert_options=csv.ConvertOptions(
                    include_columns=cols, column_types={k: pa.string() for k in cols}
                ),
            )
            for batch in batches:
                total += len(batch)
                active = batch.filter(
                    pc.and_(
                        pc.equal(batch["Action type"], "NEWT"),
                        pc.equal(batch["Event type"], "TRAD"),
                    )
                )
                counts["other_action_or_event"] += len(batch) - len(active)
                for row in active.to_pylist():
                    obs = observation(asset, row, fx, day, counts)
                    if obs is None:
                        continue
                    family, years, amount = obs
                    ccy = row["Notional currency-Leg 1"]
                    if family == "fx":
                        ccy = "/".join(sorted((ccy, row["Notional currency-Leg 2"])))
                    if platform:
                        ccy += "|" + (row["Platform identifier"] or "Missing")
                    selected[family + "|" + ccy].append((years, amount))
    total += counts.get("malformed_csv", 0)
    retained = sum(map(len, selected.values()))
    if total != retained + sum(counts.values()):
        raise ValueError(path.name)
    meta = dict(
        file=path.name,
        sha256=digest,
        records=total,
        retained=retained,
        excluded=dict(sorted(counts.items())),
    )
    np.savez(dest, metadata=json.dumps(meta), **{k: np.array(v) for k, v in selected.items()})
    print(path.name, total, retained, flush=True)
    return meta | {"cache": dest}


def obtain(folder, name, url):
    path = folder / name
    if path.exists():
        return path
    for attempt in range(3):
        try:
            with urlopen(url, timeout=180) as response:
                body = response.read()
            temp = path.with_suffix(".part")
            temp.write_bytes(body)
            if name.endswith(".zip") and not zipfile.is_zipfile(temp):
                raise ValueError(f"Invalid archive {name}")
            temp.replace(path)
            return path
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def knots(rows):
    return np.quantile(rows, PROBS, axis=0).round(10).T.tolist()


def summarise(groups, fit):
    rows = np.concatenate(list(groups.values()))
    tenor = np.searchsorted(TENOR_BOUNDARIES, rows[:, 0])
    result = dict(
        count=len(rows),
        currency={k: len(v) for k, v in groups.items()},
        tenor={label: int((tenor == i).sum()) for i, label in enumerate(BANDS)},
        knots=knots(rows),
    )
    if fit:
        cells = []
        for currency, sample in groups.items():
            bands = np.searchsorted(TENOR_BOUNDARIES, sample[:, 0])
            for i, label in enumerate(BANDS):
                cell = sample[bands == i]
                if not len(cell):
                    continue
                pool = "cell"
                values = cell
                if len(cell) < 20:
                    pool = "tenor"
                    values = rows[tenor == i]
                if len(values) < 20:
                    pool = "family"
                    values = rows
                cells.append(
                    dict(currency=currency, band=label, n=len(cell), pool=pool, knots=knots(values))
                )
        result["cells"] = cells
    return result


def window(paths, fit):
    groups = defaultdict(lambda: defaultdict(list))
    for row in paths:
        if (row["day"] < str(SPLIT)) != fit:
            continue
        with np.load(row["cache"]) as data:
            for key in data.files:
                if key != "metadata":
                    family, currency = key.split("|")
                    groups[family][currency].append(data[key])
    return {
        family: summarise({c: np.concatenate(v) for c, v in sample.items()}, fit)
        for family, sample in groups.items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path("scratch/raw"))
    parser.add_argument("--output", type=Path, default=Path("scratch/market.json"))
    args = parser.parse_args()
    cache = args.folder / "reduced-v1"
    cache.mkdir(parents=True, exist_ok=True)
    source = obtain(args.folder, "ecb.csv", ECB)
    fx = ecb_snapshot(source, FX_DAY)[1]

    def process(spec):
        day, asset, name, url = spec
        return dict(
            day=str(day), url=url, **extract(obtain(args.folder, name, url), day, asset, fx, cache)
        )

    with ThreadPoolExecutor(3) as pool:
        paths = list(pool.map(process, reports()))
    result = dict(
        ecb=ECB,
        fx=fx,
        fx_day=str(FX_DAY),
        split=str(SPLIT),
        fit=window(paths, True),
        holdout=window(paths, False),
    )
    for row in paths:
        del row["cache"]
    result["reports"] = paths
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
