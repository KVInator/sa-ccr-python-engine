"""Estimate annual innovation scales and dependence on common FRED dates."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def fit(root: Path):
    series = ["DGS2", "DEXUSEU", "SP500", "BAA10Y"]
    panel = (
        pd.concat(
            [pd.read_csv(root / f"{s}.csv", index_col=0, parse_dates=True)[s] for s in series],
            axis=1,
        )
        .sort_index()
        .loc["2019":"2025"]
        .dropna()
    )
    if len(panel) < 1500 or panel.index.has_duplicates or (panel.iloc[:, 1:] <= 0).any().any():
        raise ValueError("Incomplete or invalid market panel")
    shocks = np.log(panel.iloc[:, 1:]).diff()
    shocks.insert(0, "DGS2", panel.DGS2.diff() / 100)
    shocks = shocks.dropna()
    return dict(
        series=series,
        start=str(panel.index[0].date()),
        end=str(panel.index[-1].date()),
        changes=len(shocks),
        sigma=(shocks.std() * np.sqrt(250)).tolist(),
        correlation=shocks.corr().values.tolist(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("scratch/fred"))
    args = parser.parse_args()
    print(json.dumps(fit(args.directory), indent=2, allow_nan=False))
