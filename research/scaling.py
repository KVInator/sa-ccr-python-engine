"""Benchmark cold processes with fixed portfolios and repeated engine calls."""

import json
import platform
import resource
import subprocess
import sys
from math import fsum
from statistics import median
from time import perf_counter

from saccr.analytics.demo import DEMO_SEED, generate_demo
from saccr import SaccrEngine


def measure(size: int) -> dict:
    portfolio = generate_demo(DEMO_SEED, size // 100, 100)
    engine = SaccrEngine()
    times, totals = [], []
    for _ in range(3):
        start = perf_counter()
        results = engine.calculate(portfolio)
        times.append(perf_counter() - start)
        totals.append(fsum(row.ead for row in results))
        del results
    if len(set(totals)) != 1 or len(portfolio.trades) != size:
        raise RuntimeError("Inconsistent portfolio size or repeated total")
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(
        trades=size,
        ead=totals[0],
        median_seconds=median(times),
        seconds=times,
        peak_mib=rss / (1024**2 if sys.platform == "darwin" else 1024),
    )


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print(json.dumps(measure(int(sys.argv[1]))))
    else:
        print(platform.system(), platform.machine(), platform.python_version(), flush=True)
        for n in [100, 1000, 10000, 100000]:
            subprocess.run([sys.executable, "-m", "research.scaling", str(n)], check=True)
