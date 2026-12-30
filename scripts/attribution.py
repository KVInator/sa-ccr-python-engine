"""Reprice the synthetic USD portfolio and export the exposure bridge."""

import argparse

from saccr.analytics.attribution import Attribution
from saccr.reporting.options import workbook_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frequency", type=int, choices=(1, 2, 4), default=1)
    parser.add_argument("--audit", type=workbook_path)
    args = parser.parse_args()
    study = Attribution(args.frequency)
    for r in study.bridge:
        print(f"{r['stage']:20} {r['change']:+15,.2f} {r['ead']:15,.2f}")
    if args.audit:
        study.write_audit(args.audit)


if __name__ == "__main__":
    main()
