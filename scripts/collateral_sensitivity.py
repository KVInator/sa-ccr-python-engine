"""Export matched cash and bond input portfolios, Excel audits and full-precision results."""

import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory

from saccr.analytics.collateral_study import CollateralStudy
from saccr.reporting.io import write_portfolio


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--figure", type=Path, help="write a PNG using the notebook extra")
    args = parser.parse_args()

    comparison = CollateralStudy()
    rows = comparison.rows()
    destination = args.output_dir
    if destination.exists():
        parser.error(f"output directory already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".collateral-", dir=destination.parent) as work:
        output = Path(work) / "study"
        for case, study in comparison.cases.items():
            write_portfolio(study.source.portfolio, output / case.value)
            study.write_audit(output / f"{case.value}.xlsx", study.base)
        with (output / "comparison.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        output.rename(destination)

    if args.figure:
        from saccr.reporting.charts import collateral_comparison_chart

        args.figure.parent.mkdir(parents=True, exist_ok=True)
        collateral_comparison_chart(rows, "USD").save(str(args.figure), scale_factor=2)
    print(f"Matched collateral study written to {destination}")


if __name__ == "__main__":
    main()
