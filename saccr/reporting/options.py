"""Common output options for reproducible study commands."""

import argparse
from pathlib import Path


def workbook_path(value: str) -> Path:
    path = Path(value)
    if path.suffix.lower() != ".xlsx":
        raise argparse.ArgumentTypeError("--audit requires an .xlsx file")
    return path


def study_parser(description: str | None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--audit", type=workbook_path, help="Write Excel evidence to this .xlsx file"
    )
    parser.add_argument("--figures", type=Path, help="Directory for rendered PNG charts")
    return parser


def study_options(parser: argparse.ArgumentParser) -> argparse.Namespace:
    args = parser.parse_args()
    if args.figures:
        try:
            args.figures.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            parser.error(str(exc))
    return args
