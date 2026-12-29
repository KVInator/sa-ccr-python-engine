"""Replay the FX model decision and export the validation evidence offline."""

import argparse
from pathlib import Path

from saccr.validation.flow_study import FlowValidation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--figures", type=Path)
    args = parser.parse_args()
    study = FlowValidation()
    print("FX notional distributions and matched synthetic USD exposure")
    for period in ("Replay", "Retest"):
        print(f"{period:12}{'Model':15}{'Log W1':>10}{'Median gap':>14}{'EAD':>18}{'EAD gap':>11}")
        for row in study.comparison(period, study.selected):
            print(
                f"{row['first']:12}{row['model']:15}{row['wasserstein']:10.4f}{row['gap']:14.1%}{row['ead']:18,.2f}{row['ead_gap']:11.1%}"
            )
    if args.audit:
        if args.audit.suffix.lower() != ".xlsx":
            parser.error("--audit requires an .xlsx file")
        study.write_audit(args.audit)
    if args.figures:
        from saccr.reporting.flow_charts import decision_chart, drift_chart

        args.figures.mkdir(parents=True, exist_ok=True)
        for name, chart in (("retest", decision_chart(study)), ("drift", drift_chart(study))):
            chart.save(args.figures / (name + ".png"), scale_factor=1.5)


if __name__ == "__main__":
    main()
