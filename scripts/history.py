"""Inspect the released replay or a locally rebuilt history."""

import argparse
import json
from pathlib import Path

from saccr.analytics.history import HistoricalStudy
from saccr.reporting.options import workbook_path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", type=Path)
    parser.add_argument("--audit", type=workbook_path)
    args = parser.parse_args()
    study = HistoricalStudy(json.loads(args.history.read_text()) if args.history else None)
    print("Start       End          Market USD     Margin USD    Closing USD")
    for w in study.summary:
        print(
            f"{w['start']}  {w['end']} {w['market']:14,.2f} {w['margin']:14,.2f} {w['closing']:14,.2f}"
        )
    if args.audit:
        study.write_audit(args.audit)


if __name__ == "__main__":
    main()
