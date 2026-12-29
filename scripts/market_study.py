"""Compare public flows out of time and replay a separate QuantLib swap experiment."""

from saccr.analytics.market import FLOW_SEED
from saccr.analytics.market_study import MarketStudy
from saccr.reporting.options import study_options, study_parser


def main() -> None:
    parser = study_parser(__doc__)
    parser.add_argument("--seed", type=int, default=FLOW_SEED)
    args = study_options(parser)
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
        study.write_audit(args.audit)
    if args.figures:
        from saccr.reporting.charts import curve_chart, holdout_chart

        holdout_chart(study.flow.rows).save(args.figures / "holdout.png", scale_factor=1.5)
        curve_chart(study.pricing.rows).save(args.figures / "curves.png", scale_factor=1.5)
    if not all(r["match"] for r in study.checks):
        raise SystemExit("Numerical reference mismatch")


if __name__ == "__main__":
    main()
