"""Download FRED observations to scratch and rebuild the historical replay."""

import argparse
import json
from pathlib import Path
from urllib.request import urlopen

from saccr.analytics.history import SERIES, build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("scratch/fred"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    root = args.directory
    root.mkdir(parents=True, exist_ok=True)
    if args.download:
        for code in SERIES:
            with urlopen(
                f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={code}", timeout=90
            ) as response:
                data = response.read()
            if code.encode() not in data.splitlines()[0]:
                raise ValueError(code)
            (root / f"{code}.csv").write_bytes(data)
    result = build(root)
    path = root / "history.json"
    path.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n")
    print(path)


if __name__ == "__main__":
    main()
