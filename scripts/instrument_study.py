"""Report the instrument comparison and optionally regenerate the published figures."""

import argparse
from pathlib import Path

from saccr.analytics.instruments import InstrumentStudy, instrument_checks
from saccr.reporting.report import schedule_rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figures", type=Path)
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--reference", type=Path, help="Fresh independent instrument capture")
    args = parser.parse_args()
    study = InstrumentStudy()
    checks = instrument_checks(study, args.reference)
    print(f"Numerical reference checks {sum(c['match'] for c in checks)}/{len(checks)}")
    if not all(c["match"] for c in checks):
        raise SystemExit("Instrument comparison outside tolerance")
    print(f"{'Case':30}{'Add-on (USD)':>16}{'EAD (USD)':>16}")
    for row in study.rows():
        print(f"{row['case']:30}{row['addon']:16,.2f}{row['ead']:16,.2f}")
    if args.audit:
        if args.audit.suffix.lower() != ".xlsx":
            parser.error("--audit requires an .xlsx file")
        study.exposures.write_audit(args.audit, study.exposures.base)
    if args.figures:
        from saccr.reporting.charts import schedule_chart, swaption_chart

        args.figures.mkdir(exist_ok=True, parents=True)
        schedule_chart(list(schedule_rows(study.portfolio))).save(
            args.figures / "notionals.png", scale_factor=1.5
        )
        swaption_chart(study.rows()).save(args.figures / "swaptions.png", scale_factor=1.5)


if __name__ == "__main__":
    main()
