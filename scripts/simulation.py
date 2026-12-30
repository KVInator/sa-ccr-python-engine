"""Run the matched one-year benchmark."""

import argparse

from saccr.analytics.monte_carlo import Simulation
from saccr.reporting.options import workbook_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths", type=int, default=32768)
    parser.add_argument("--seed", type=int, default=150)
    parser.add_argument("--independent", action="store_true")
    parser.add_argument("--audit", type=workbook_path)
    args = parser.parse_args()
    try:
        study = Simulation(args.paths, args.seed, args.independent)
    except ValueError as exc:
        parser.error(str(exc))
    print("Case                EPE    Effective EPE      EPE SE       Year 1 P99       SA-CCR EAD")
    for r in study.summary:
        print(
            f"{r['case']:10} {r['epe']:12,.2f} {r['effective_epe']:15,.2f} {r['se']:11,.2f} {r['p99']:16,.2f} {r['ead']:16,.2f}"
        )
    print(f"Equity reference deviation: {study.validation[0]['z']:.3f} standard errors")
    if args.audit:
        study.write_audit(args.audit)


if __name__ == "__main__":
    main()
