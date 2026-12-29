"""Compare the original book with independent MPOR and received-VM stresses."""

import argparse
from pathlib import Path

from saccr.analytics.scenarios import ExposureStudy, MarginShocks
from saccr.reporting.io import load_portfolio
from saccr.reporting.views import scenario_rows


def main() -> None:
    defaults = MarginShocks()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portfolio", type=Path, required=True)
    parser.add_argument("--mpor-days", type=int, default=defaults.extra_mpor_days)
    parser.add_argument("--received-vm-percent", type=float, default=defaults.received_vm_percent)
    parser.add_argument("--figure", type=Path, help="save a PNG figure with the notebook extra")
    args = parser.parse_args()
    source = load_portfolio(args.portfolio)
    study = ExposureStudy(source, MarginShocks(args.mpor_days, args.received_vm_percent))
    rows = scenario_rows(study.compare())
    currency = source.portfolio.fx.reporting_currency
    print(f"Reporting currency {currency}")
    print("| Case | Pre-cap RC | Pre-cap PFE | Final EAD | EAD change | Binding unmargined caps |")
    print("|---|---:|---:|---:|---:|---:|")
    for row in rows:
        change = row["ead_change_rate"]
        relative = f"{change:+.2%}" if change is not None else "n/a"
        label = row["assumption"] if row["case"] != "Base" else row["case"]
        print(
            f"| {label} | {row['replacement_cost']:,.2f} | {row['pfe']:,.2f} "
            f"| {row['final_ead']:,.2f} | {relative} | {row['binding_unmargined_caps']} |"
        )
    if args.figure:
        from saccr.reporting.charts import scenario_chart

        args.figure.parent.mkdir(parents=True, exist_ok=True)
        scenario_chart(rows, currency).save(str(args.figure), scale_factor=2)


if __name__ == "__main__":
    main()
