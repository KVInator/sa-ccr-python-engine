"""Read and write the portfolio directory format used by the CLI and dashboard."""

from __future__ import annotations

import csv
import hashlib
import json
from collections.abc import Mapping
from dataclasses import MISSING, dataclass, fields
from datetime import date
from io import StringIO
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypeVar, get_args, get_type_hints

from .domain import (
    CollateralPosition,
    FxSnapshot,
    InputError,
    Margin,
    NettingTerms,
    OptionPeriod,
    Portfolio,
    PremiumPayment,
    Trade,
    require,
)

REQUIRED_FILES = ("portfolio.json", "fx_rates.csv", "trades.csv", "netting_sets.csv")
OPTIONAL_FILES = ("option_periods.csv", "premium_payments.csv", "collateral.csv")
TABLE_TYPES = {
    "trades.csv": Trade,
    "netting_sets.csv": NettingTerms,
    "option_periods.csv": OptionPeriod,
    "premium_payments.csv": PremiumPayment,
    "collateral.csv": CollateralPosition,
}
Row = TypeVar("Row")


@dataclass(frozen=True)
class LoadedPortfolio:
    portfolio: Portfolio
    source_hashes: dict[str, str]


@dataclass(frozen=True)
class FxRow:
    currency: str
    reporting_per_unit: float


def _bool(value: str) -> bool:
    if value.lower() not in {"true", "false"}:
        raise ValueError("expected true or false")
    return value.lower() == "true"


def _record_rows(name: str, content: bytes, model: type[Row]) -> tuple[Row, ...]:
    hints = get_type_hints(model)
    required = {
        f.name for f in fields(model) if f.default is MISSING and f.default_factory is MISSING
    }
    table = csv.DictReader(StringIO(content.decode("utf-8-sig")), strict=True)
    columns = table.fieldnames or []
    require(len(columns) == len(set(columns)), f"{name}: duplicate header")
    unknown, missing = set(columns) - hints.keys(), required - set(columns)
    require(
        not unknown and not missing,
        f"{name}: missing columns {sorted(missing)}, unknown columns {sorted(unknown)}",
    )
    parsers = {key: (get_args(hints[key]) or (hints[key],))[0] for key in columns}
    rows = []
    for raw in table:
        try:
            require(
                None not in raw and all(value is not None for value in raw.values()),
                "CSV field count does not match the header",
            )
            parsed = {}
            for key, value in raw.items():
                value = value.strip()
                if value == "" and key not in required:
                    continue
                try:
                    parser = _bool if parsers[key] is bool else parsers[key]
                    parsed[key] = parser(value)
                    if parser is float and not isfinite(parsed[key]):
                        raise ValueError("expected a finite number")
                except ValueError as exc:
                    raise InputError(f"{key}: {exc}") from exc
            rows.append(model(**parsed))
        except InputError as exc:
            raise InputError(f"{name}:{table.line_num}: {exc}") from exc
    return tuple(rows)


def parse_portfolio(files: Mapping[str, bytes]) -> LoadedPortfolio:
    """Parse named UTF-8 inputs and record SHA-256 hashes of the original bytes."""
    names = set(files)
    require(set(REQUIRED_FILES) <= names, f"missing inputs {sorted(set(REQUIRED_FILES) - names)}")
    try:
        meta = json.loads(files["portfolio.json"])
        require(isinstance(meta, dict), "portfolio.json must contain an object")
        require(
            meta.keys() <= {"as_of", "reporting_currency", "rate_shifts"}
            and {"as_of", "reporting_currency"} <= meta.keys(),
            "portfolio.json requires as_of and reporting_currency, with optional rate_shifts",
        )
        require(
            isinstance(meta["as_of"], str) and isinstance(meta["reporting_currency"], str),
            "as_of and reporting_currency must be strings",
        )
        shifts = meta.get("rate_shifts", {})
        require(
            isinstance(shifts, dict) and all(type(x) in (int, float) for x in shifts.values()),
            "rate_shifts must map currency codes to numeric shifts",
        )
        fx_rows = _record_rows("fx_rates.csv", files["fx_rates.csv"], FxRow)
        rates = {r.currency: r.reporting_per_unit for r in fx_rows}
        require(len(rates) == len(fx_rows), "fx_rates.csv: duplicate currency")
        fx = FxSnapshot(date.fromisoformat(meta["as_of"]), meta["reporting_currency"], rates)
        tables = {
            name: _record_rows(name, files[name], model) if name in files else ()
            for name, model in TABLE_TYPES.items()
        }
    except (UnicodeError, csv.Error, ValueError) as exc:
        if isinstance(exc, InputError):
            raise
        raise InputError(f"invalid portfolio input: {exc}") from exc

    portfolio = Portfolio(
        fx,
        tables["trades.csv"],
        tables["netting_sets.csv"],
        tables["option_periods.csv"],
        tables["premium_payments.csv"],
        shifts,
        collateral=tables["collateral.csv"],
    )
    hashes = {
        name: hashlib.sha256(files[name]).hexdigest()
        for name in (*REQUIRED_FILES, *OPTIONAL_FILES)
        if name in files
    }
    return LoadedPortfolio(portfolio, hashes)


def load_portfolio(directory: Path) -> LoadedPortfolio:
    return parse_portfolio(
        {
            name: (directory / name).read_bytes()
            for name in (*REQUIRED_FILES, *OPTIONAL_FILES)
            if name in REQUIRED_FILES or (directory / name).is_file()
        }
    )


def _csv_bytes(model: type, rows: tuple, *, omit: tuple[str, ...] = ()) -> bytes:
    columns = [field.name for field in fields(model) if field.name not in omit]
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        values = (getattr(row, column) for column in columns)
        writer.writerow(value.value if isinstance(value, Margin) else value for value in values)
    return buffer.getvalue().encode("utf-8")


def write_portfolio(portfolio: Portfolio, directory: Path) -> None:
    """Create a new directory containing exactly one portfolio."""
    directory.parent.mkdir(parents=True, exist_ok=True)
    if directory.exists():
        raise FileExistsError(f"portfolio output already exists: {directory}")
    with TemporaryDirectory(prefix=".saccr-", dir=directory.parent) as parent:
        stage = Path(parent) / "portfolio"
        stage.mkdir()
        for name, content in portfolio_files(portfolio).items():
            (stage / name).write_bytes(content)
        stage.rename(directory)


def portfolio_files(portfolio: Portfolio) -> dict[str, bytes]:
    """Serialize a portfolio with the same input bytes for disk and in-memory runs."""
    fx = portfolio.fx
    metadata = {
        "as_of": fx.as_of.isoformat(),
        "reporting_currency": fx.reporting_currency,
        "rate_shifts": dict(portfolio.rate_shifts),
    }
    files = {
        "portfolio.json": (json.dumps(metadata, indent=2) + "\n").encode("utf-8"),
        "fx_rates.csv": _csv_bytes(
            FxRow, tuple(FxRow(currency, rate) for currency, rate in sorted(fx.rates.items()))
        ),
    }
    for name, model, rows in (
        ("trades.csv", Trade, portfolio.trades),
        ("netting_sets.csv", NettingTerms, portfolio.netting_sets),
        ("option_periods.csv", OptionPeriod, portfolio.option_periods),
        ("premium_payments.csv", PremiumPayment, portfolio.premium_payments),
        ("collateral.csv", CollateralPosition, portfolio.collateral),
    ):
        if rows or name in REQUIRED_FILES:
            omit = ()
            if model is NettingTerms and all(row.exposure_currency is None for row in rows):
                omit = ("exposure_currency",)
            files[name] = _csv_bytes(model, rows, omit=omit)
    return files
