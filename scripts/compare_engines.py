"""Compare external SA-CCR calculations, including retained discrepancies."""

import argparse
from pathlib import Path

from saccr.validation.benchmark import BenchmarkStudy


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reference", type=Path, help="fresh capture instead of the bundled snapshot"
    )
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--figures", type=Path)
    parser.add_argument(
        "--strict", action="store_true", help="exit 1 on any external difference beyond tolerance"
    )
    args = parser.parse_args()
    if args.audit and args.audit.suffix.lower() != ".xlsx":
        parser.error("--audit requires an .xlsx file")
    study = BenchmarkStudy(args.reference)
    print("sa-ccr/sa-ccr-python", study.revision)
    for label, rows in (
        ("Published checks", study.published),
        ("External cases", study.summary),
        ("External stages", study.stages),
    ):
        print(f"{label} within tolerance  {sum(r['match'] for r in rows)}/{len(rows)}")
    for row in study.summary:
        if not row["match"]:
            print(
                f"{row['case']:20}  EAD gap USD {row['difference']:+,.2f}  First difference {row['first_gap']}"
            )
    if args.audit:
        study.write_audit(args.audit)
    if args.figures:
        from saccr.reporting.charts import difference_chart, stress_grid

        args.figures.mkdir(exist_ok=True, parents=True)
        difference_chart(study.bridges).save(args.figures / "benchmark-gaps.png", scale_factor=1.5)
        stress_grid(study.family("Sweep")).save(
            args.figures / "benchmark-stresses.png", scale_factor=1.5
        )
    expected = (
        set()
        if args.strict
        else {
            (r["case"], stage)
            for r in study.bridges
            for stage in ("Front.adjusted", "Front.effective", "addon", "pfe", "ead")
        }
    )
    observed = {(r["case"], r["stage"]) for r in study.stages if not r["match"]}
    return int(any(not r["match"] for r in study.published) or observed != expected)


if __name__ == "__main__":
    raise SystemExit(main())
