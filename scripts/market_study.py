"""Compare public flows out of time and replay a separate QuantLib swap experiment."""

import argparse
from pathlib import Path

from saccr.analytics.market_study import MarketStudy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--figures", type=Path)
    parser.add_argument("--seed", type=int, default=20261211)
    args = parser.parse_args()
    study = MarketStudy(args.seed)
    print(f"Retained {study.retained:,} of {study.records:,} reports")
    print(
        f"{'Family':25}{'Fit':>11}{'Holdout':>11}{'Median gap':>13}{'Currency TV':>14}{'Tenor TV':>11}"
    )
    for r in study.flow.rows:
        print(
            f"{r['family']:25}{r['fit']:11,}{r['holdout']:11,}{r['median_gap']:13.1%}{r['currency_tv']:14.1%}{r['tenor_tv']:11.1%}"
        )
    for r in study.pricing.rows:
        print(f"{r['rate']:.0%} curve   EAD EUR {r['ead']:13,.2f}   change {r['change']:+13,.2f}")
    if args.audit:
        if args.audit.suffix.lower() != ".xlsx":
            parser.error("--audit requires an .xlsx file")
        study.write_audit(args.audit)
    if args.figures:
        from saccr.reporting.charts import curve_chart, holdout_chart

        args.figures.mkdir(exist_ok=True, parents=True)
        holdout_chart(study.flow.rows).save(args.figures / "holdout.png", scale_factor=1.5)
        curve_chart(study.pricing.rows).save(args.figures / "curves.png", scale_factor=1.5)
    if not all(r["match"] for r in study.checks):
        raise SystemExit("Numerical reference mismatch")


if __name__ == "__main__":
    main()
