"""Command-line interface for portfolio inputs and exposure reports."""

import argparse
import logging
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from saccr.analytics.agreement_study import AgreementCase, AgreementRun, agreement_source
from saccr.analytics.demo import (
    DEMO_COUNTERPARTIES,
    DEMO_SEED,
    DEMO_TRADES_PER_COUNTERPARTY,
    generate_demo,
)
from saccr.analytics.instruments import instrument_portfolio
from saccr.analytics.scenarios import ExposureStudy, MarginShocks, Scenario
from saccr.core.domain import InputError
from saccr.reporting.io import (
    agreement_files,
    load_agreements,
    load_portfolio,
    write_inputs,
    write_portfolio,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="saccr", description=__doc__)
    parser.add_argument("--verbose", action="store_true", help="Log run settings to stderr")
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="generate a market-calibrated synthetic portfolio")
    demo.add_argument("--output-dir", type=Path, required=True)
    demo.add_argument("--seed", type=int, default=DEMO_SEED)
    demo.add_argument("--counterparties", type=int, default=DEMO_COUNTERPARTIES)
    demo.add_argument("--trades-per-counterparty", type=int, default=DEMO_TRADES_PER_COUNTERPARTY)
    instruments = commands.add_parser("instruments", help="write the matched instrument examples")
    instruments.add_argument("--output-dir", type=Path, required=True)
    calculate = commands.add_parser(
        "calculate", help="calculate exposure and export the audit workbook"
    )
    calculate.add_argument("--portfolio", type=Path, required=True)
    calculate.add_argument("--output", type=Path, required=True)
    agreements = commands.add_parser("agreements", help="reconcile legal sets and VM agreements")
    inputs = agreements.add_mutually_exclusive_group()
    inputs.add_argument("--portfolio", type=Path)
    inputs.add_argument(
        "--case", choices=[c.name.lower() for c in AgreementCase], default="received"
    )
    agreements.add_argument("--output", type=Path, required=True)
    agreements.add_argument("--output-dir", type=Path, help="write normalised agreement inputs")
    defaults = MarginShocks()
    calculate.add_argument(
        "--scenario", choices=[s.value for s in Scenario], default=Scenario.BASE.value
    )
    calculate.add_argument("--mpor-days", type=int, default=defaults.extra_mpor_days)
    calculate.add_argument(
        "--received-vm-percent", type=float, default=defaults.received_vm_percent
    )
    args = parser.parse_args(argv)
    if args.verbose:
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        try:
            release = version("sa-ccr-python-engine")
        except PackageNotFoundError:
            release = "source"
        logging.getLogger(__name__).info("saccr %s | %s", release, vars(args))
    try:
        if args.command == "instruments":
            portfolio = instrument_portfolio()
            write_portfolio(portfolio, args.output_dir)
            print(f"Wrote {len(portfolio.trades)} instrument cases to {args.output_dir}")
            return 0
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
        if args.command == "agreements":
            data = (
                load_agreements(args.portfolio)
                if args.portfolio
                else agreement_source(AgreementCase[args.case.upper()])
            )
            analysis = AgreementRun(data)
            if args.output_dir:
                write_inputs(agreement_files(data.book), args.output_dir)
            analysis.write_audit(args.output)
            print(f"Portfolio EAD {data.book.portfolio.fx.reporting_currency} {analysis.ead:,.2f}")
            print(f"Audit workbook {args.output}")
            return 0
        source = load_portfolio(args.portfolio)
        study = ExposureStudy(source, MarginShocks(args.mpor_days, args.received_vm_percent))
        run = study.run(Scenario(args.scenario))
        study.write_audit(args.output, run)
        fx = source.portfolio.fx
        print(
            f"{fx.as_of} | {len(source.portfolio.trades):,} trades | {len(run.results)} netting sets"
        )
        print(f"Portfolio EAD {fx.reporting_currency} {run.ead:,.2f}")
        print(f"Audit workbook {args.output}")
        return 0
    except (InputError, OSError) as exc:
        print(f"saccr: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
