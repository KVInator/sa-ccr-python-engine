"""Command-line interface for portfolio inputs and exposure reports."""

import argparse
import sys
from math import fsum
from pathlib import Path

from .demo import generate_demo
from .domain import InputError
from .engine import SaccrEngine
from .io import load_portfolio, write_portfolio
from .report import export_workbook


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="saccr", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="generate a market-calibrated synthetic portfolio")
    demo.add_argument("--output-dir", type=Path, required=True)
    demo.add_argument("--seed", type=int, default=20261204)
    demo.add_argument("--counterparties", type=int, default=64)
    demo.add_argument("--trades-per-counterparty", type=int, default=64)
    calculate = commands.add_parser(
        "calculate", help="calculate exposure and export the audit workbook"
    )
    calculate.add_argument("--portfolio", type=Path, required=True)
    calculate.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "demo":
            portfolio = generate_demo(args.seed, args.counterparties, args.trades_per_counterparty)
            write_portfolio(portfolio, args.output_dir)
            print(
                f"Wrote {len(portfolio.trades):,} trades and {len(portfolio.netting_sets)} "
                f"netting sets to {args.output_dir}"
            )
            return 0
        if args.output.suffix.lower() != ".xlsx":
            raise InputError("output must have the .xlsx extension")
        source = load_portfolio(args.portfolio)
        results = SaccrEngine().calculate(source.portfolio)
        export_workbook(args.output, source.portfolio, results, source.source_hashes)
        fx = source.portfolio.fx
        ead = fsum(r.ead for r in results)
        print(f"{fx.as_of} | {len(source.portfolio.trades):,} trades | {len(results)} netting sets")
        print(f"Portfolio EAD {fx.reporting_currency} {ead:,.2f}")
        print(f"Audit workbook {args.output}")
        return 0
    except (InputError, OSError) as exc:
        print(f"saccr: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
