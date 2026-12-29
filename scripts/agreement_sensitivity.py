"""Reproduce the matched agreement comparison and optional static figure."""

import argparse
from pathlib import Path

from saccr.analytics.agreement_study import AgreementStudy


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figure", type=Path)
    args = parser.parse_args()
    rows = AgreementStudy().rows()
    print(f"{'Arrangement (USD)':30}{'RC':>14}{'PFE':>14}{'EAD':>14}")
    for row in rows:
        print(f"{row['case']:30}{row['rc']:14,.2f}{row['pfe']:14,.2f}{row['ead']:14,.2f}")
    if args.figure:
        from saccr.reporting.charts import agreement_chart

        args.figure.parent.mkdir(exist_ok=True, parents=True)
        agreement_chart(rows).save(args.figure, scale_factor=2)


if __name__ == "__main__":
    main()
