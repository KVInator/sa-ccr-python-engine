"""Regenerate the published historical and simulation figures and their source tables."""

import argparse
from pathlib import Path

from saccr.analytics.attribution import Attribution
from saccr.analytics.history import HistoricalStudy
from saccr.analytics.monte_carlo import Simulation
from saccr.reporting.bridge import history_chart, waterfall
from saccr.reporting.profiles import exposure_chart


def render(output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    attribution = Attribution()
    history = HistoricalStudy()
    simulation = Simulation()
    for name, study in (
        ("attribution", attribution),
        ("history", history),
        ("simulation", simulation),
    ):
        study.write_audit(output / f"{name}.xlsx")
    charts = {
        "attribution": waterfall(attribution),
        "history": history_chart(history.windows[1]),
        "mc-ee": exposure_chart(simulation),
        "mc-p99": exposure_chart(simulation, "p99"),
        "mc-collateral": exposure_chart(simulation, "p99", collateral_only=True),
    }
    for name, chart in charts.items():
        chart.save(output / f"{name}.png", scale_factor=1.5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("scratch/exhibits"))
    render(parser.parse_args().output)
