"""Recalculate a fixed portfolio under two cash-margin stresses."""

import argparse
from dataclasses import replace
from math import fsum
from pathlib import Path

from saccr import SaccrEngine
from saccr.io import load_portfolio


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portfolio", type=Path, required=True)
    args = parser.parse_args()
    portfolio = load_portfolio(args.portfolio).portfolio
    engine = SaccrEngine()
    base = engine.calculate(portfolio)
    mpor = {r.terms.netting_set_id: r.exposure.mpor_days for r in base}
    delayed_closeout = replace(
        portfolio,
        netting_sets=tuple(
            replace(terms, estimated_mpor_days=mpor[terms.netting_set_id] + 10)
            if terms.margin.is_margined
            else terms
            for terms in portfolio.netting_sets
        ),
    )
    reduced_vm = replace(
        portfolio,
        netting_sets=tuple(
            replace(terms, vm=0.5 * terms.vm) if terms.vm > 0 else terms
            for terms in portfolio.netting_sets
        ),
    )
    print(f"Reporting currency {portfolio.fx.reporting_currency}")
    print("| Case | Pre-cap RC | Pre-cap PFE | Final EAD | EAD change | Binding unmargined caps |")
    print("|---|---:|---:|---:|---:|---:|")
    base_ead = fsum(r.ead for r in base)
    for name, results in (
        ("Base", base),
        ("Effective MPOR +10 business days", engine.calculate(delayed_closeout)),
        ("Received VM reduced by half", engine.calculate(reduced_vm)),
    ):
        ead = fsum(r.ead for r in results)
        rc = fsum(r.exposure.replacement_cost for r in results)
        pfe = fsum(r.exposure.pfe for r in results)
        count = sum(r.binding_cap == "unmargined_ead" for r in results)
        relative = f"{ead / base_ead - 1:+.2%}" if base_ead else "n/a"
        print(f"| {name} | {rc:,.2f} | {pfe:,.2f} | {ead:,.2f} | {relative} | {count} |")


if __name__ == "__main__":
    main()
