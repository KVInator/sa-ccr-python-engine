"""Excel export of input trades, component exposures, and reconciled totals."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict
from itertools import chain
from math import fsum
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import BinaryIO

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from saccr.core.domain import Portfolio, Trade
from saccr.core.engine import Exposure, NettingSetExposure
from saccr.core.rules import ALPHA, MULTIPLIER_FLOOR
from saccr.core.trades import HedgeKey, TradeExposure

CellValue = str | bool | float | int | None
Record = dict[str, CellValue]


def summary_rows(results: tuple[NettingSetExposure, ...]) -> list[Record]:
    return [
        {
            "counterparty_id": item.terms.counterparty_id,
            "netting_set_id": item.terms.netting_set_id,
            "margin": item.terms.margin.value,
            "mpor_business_days": item.exposure.mpor_days,
            "market_value": item.exposure.market_value,
            "vm": item.exposure.collateral_value.vm,
            "nica": item.exposure.collateral_value.nica,
            "threshold": item.terms.threshold,
            "minimum_transfer": item.terms.minimum_transfer,
            "collateral": item.exposure.collateral,
            "replacement_cost": item.exposure.replacement_cost,
            "aggregate_addon": item.exposure.addon,
            "multiplier": item.exposure.multiplier,
            "pfe": item.exposure.pfe,
            "ead_before_caps": item.exposure.ead,
            "unmargined_rc": item.unmargined.replacement_cost if item.unmargined else None,
            "unmargined_addon": item.unmargined.addon if item.unmargined else None,
            "unmargined_multiplier": item.unmargined.multiplier if item.unmargined else None,
            "unmargined_pfe": item.unmargined.pfe if item.unmargined else None,
            "unmargined_ead_ceiling": item.unmargined.ead if item.unmargined else None,
            "premium_ceiling": item.premium_ceiling,
            "binding_cap": item.binding_cap,
            "cap_adjustment": item.ead - item.exposure.ead,
            "final_ead": item.ead,
        }
        for item in results
    ]


def counterparty_rows(results: tuple[NettingSetExposure, ...]) -> list[Record]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for result in results:
        grouped[result.terms.counterparty_id].append(result.ead)
    return [
        {"counterparty_id": name, "netting_sets": len(eads), "final_ead": fsum(eads)}
        for name, eads in sorted(grouped.items())
    ]


def _key(key: HedgeKey) -> Record:
    return {
        "asset_class": key.asset.value,
        "hedging_group": key.group,
        "risk_treatment": key.treatment,
        "basis_pair": "/".join(key.basis) or None,
    }


def _component(row: TradeExposure) -> Record:
    return {
        **_key(row.risk.hedge),
        "trade_id": row.trade_id,
        "component": row.component,
        "product": row.product,
        "subset": row.risk.subset,
        "category": row.risk.category,
        "S_years": row.start_years,
        "E_years": row.end_years,
        "T_years": row.expiry_years,
        "M_years": row.maturity_years,
        "supervisory_duration": row.supervisory_duration,
        "option_type": row.option_type,
        "underlying": row.underlying,
        "strike": row.strike,
        "rate_shift": row.rate_shift,
        "supervisory_volatility": (row.risk.volatility if row.option_type else None),
        "adjusted_notional": row.adjusted_notional,
        "supervisory_delta": row.supervisory_delta,
        "maturity_factor": row.maturity_factor,
        "effective_notional": row.effective_notional,
        "supervisory_factor": row.risk.factor,
        "correlation": row.risk.correlation,
        "attachment": row.attachment,
        "detachment": row.detachment,
        "digital_lower_strike": row.digital.lower_strike if row.digital else None,
        "digital_upper_strike": row.digital.upper_strike if row.digital else None,
        "digital_lower_delta": row.digital.lower_delta if row.digital else None,
        "digital_upper_delta": row.digital.upper_delta if row.digital else None,
        "digital_uncapped_effective": row.digital.uncapped_effective_notional
        if row.digital
        else None,
        "digital_effective_ceiling": row.digital.effective_notional_ceiling
        if row.digital
        else None,
    }


def _views(item: NettingSetExposure) -> Iterable[tuple[Record, Exposure]]:
    values = [("as_calculated", item.exposure)]
    if item.unmargined is not None:
        values.append(("unmargined_cap", item.unmargined))
    for name, exposure in values:
        yield (
            {
                "counterparty_id": item.terms.counterparty_id,
                "netting_set_id": item.terms.netting_set_id,
                "exposure_view": name,
            },
            exposure,
        )


def collateral_rows(item: NettingSetExposure) -> Iterable[Record]:
    """Show collateral inputs and recognised amounts separately for each exposure view."""
    for key, exposure in _views(item):
        for row in exposure.collateral_value.items:
            yield {
                **key,
                **asdict(row.position),
                "exposure_currency": row.exposure_currency,
                "reporting_per_unit": row.reporting_per_unit,
                "signed_gross": row.signed_gross,
                "haircut_days": row.haircut_days,
                "security_haircut_10d": row.security_haircut_10d,
                "fx_haircut_10d": row.fx_haircut_10d,
                "applied_haircut": row.applied_haircut,
                "treatment": row.treatment,
                "signed_adjusted": row.signed_adjusted,
            }


def trade_component_rows(exposure: Exposure) -> Iterable[Record]:
    return (_component(row) for row in exposure.trades)


def hedging_set_rows(exposure: Exposure) -> Iterable[Record]:
    return ({**_key(row.key), "addon": row.addon} for row in exposure.hedges)


AUDIT_SCHEMA = "1.0"


def audit_workbook() -> Workbook:
    """Label the export contract without changing any worksheet positions."""
    book = Workbook(write_only=True)
    book.properties.creator = "SA-CCR Python Engine"
    book.properties.subject = f"SA-CCR audit schema {AUDIT_SCHEMA}"
    return book


def write_sheet(book: Workbook, name: str, rows: Iterable[Record]) -> None:
    sheet = book.create_sheet(name)
    sheet.freeze_panes = "A2"
    iterator = iter(rows)
    first = next(iterator, None)
    if first is None:
        return
    columns = tuple(first)
    heading = []
    for index, name in enumerate(columns, 1):
        width = 68 if name == "value" else max(16, min(38, len(name) + 3))
        sheet.column_dimensions[get_column_letter(index)].width = width
        cell = WriteOnlyCell(sheet, value=name)
        cell.font = Font(color="FFFFFF", bold=True)
        cell.fill = PatternFill("solid", fgColor="19364A")
        heading.append(cell)
    sheet.append(heading)
    row_count = 1
    for record in chain((first,), iterator):
        cells = []
        for name in columns:
            value = record[name]
            cell = WriteOnlyCell(sheet, value=value)
            if isinstance(value, str):
                cell.data_type = "s"
            elif isinstance(value, float):
                cell.number_format = "#,##0.000000;[Red](#,##0.000000);0"
            cells.append(cell)
        sheet.append(cells)
        row_count += 1
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{row_count}"


def schedule_rows(portfolio: Portfolio) -> Iterable[Record]:
    for schedule in portfolio.schedules.values():
        average = schedule.average
        for period in schedule.periods:
            yield {
                **asdict(period),
                "weight": schedule.weight(period),
                "weighted_notional": period.notional * schedule.weight(period),
                "average_notional": average,
            }


def lifecycle_sheets(book: Workbook, portfolio: Portfolio) -> None:
    if portfolio.exercise_dates:
        write_sheet(
            book,
            "Exercise Dates",
            (
                asdict(row)
                for row in sorted(
                    portfolio.exercise_dates, key=lambda d: (d.trade_id, d.exercise_years)
                )
            ),
        )
    if portfolio.schedules:
        write_sheet(book, "Notional Schedule", schedule_rows(portfolio))


def _trade_row(trade: Trade) -> Record:
    return asdict(trade)


def _write_workbook(
    target: BinaryIO | Path,
    portfolio: Portfolio,
    results: tuple[NettingSetExposure, ...],
    source_hashes: Mapping[str, str],
    scenario: Mapping[str, CellValue] | None,
) -> None:
    book = audit_workbook()
    fx = portfolio.fx
    metadata: dict[str, CellValue] = {
        "framework": "Basel CRE52 (2023-01-01 consolidated text)",
        "as_of": fx.as_of.isoformat(),
        "reporting_currency": fx.reporting_currency,
        "alpha": ALPHA,
        "multiplier_floor": MULTIPLIER_FLOOR,
        "original_trades": len(portfolio.trades),
        "netting_sets": len(results),
        "portfolio_ead": fsum(item.ead for item in results),
    }
    if scenario is not None:
        metadata.update(scenario)
    metadata.update({f"sha256 {name}": value for name, value in source_hashes.items()})
    write_sheet(book, "Run", ({"field": key, "value": value} for key, value in metadata.items()))
    write_sheet(book, "Counterparties", counterparty_rows(results))
    write_sheet(book, "Netting Sets", summary_rows(results))
    if portfolio.collateral:
        write_sheet(book, "Collateral", (row for item in results for row in collateral_rows(item)))
    lifecycle_sheets(book, portfolio)
    write_sheet(book, "Trades", (_trade_row(t) for t in portfolio.trades))
    write_sheet(
        book,
        "Trade Exposures",
        (
            {**key, **row}
            for item in results
            for key, exposure in _views(item)
            for row in trade_component_rows(exposure)
        ),
    )
    write_sheet(
        book,
        "Subsets",
        (
            {
                **key,
                **_key(row.hedge),
                "subset": row.subset,
                "effective_notional": row.effective_notional,
                "supervisory_factor": row.supervisory_factor,
                "signed_addon": row.signed_addon,
                "correlation": row.correlation,
            }
            for item in results
            for key, exposure in _views(item)
            for row in exposure.subsets
        ),
    )
    write_sheet(
        book,
        "Hedging Sets",
        (
            {**key, **row}
            for item in results
            for key, exposure in _views(item)
            for row in hedging_set_rows(exposure)
        ),
    )
    write_sheet(
        book,
        "Asset Classes",
        (
            {**key, "asset_class": asset.value, "addon": addon}
            for item in results
            for key, exposure in _views(item)
            for asset, addon in exposure.asset_addons
        ),
    )
    write_sheet(book, "Option Schedule", (asdict(row) for row in portfolio.option_periods))
    write_sheet(book, "Premium Payments", (asdict(row) for row in portfolio.premium_payments))
    write_sheet(
        book,
        "FX Rates",
        (
            {
                "currency": code,
                "reporting_per_unit": rate,
                "rate_shift": portfolio.rate_shifts.get(code),
            }
            for code, rate in sorted(fx.rates.items())
        ),
    )
    book.save(target)


def export_workbook(
    target: Path | BinaryIO,
    portfolio: Portfolio,
    results: tuple[NettingSetExposure, ...],
    source_hashes: Mapping[str, str],
    *,
    scenario: Mapping[str, CellValue] | None = None,
) -> None:
    """Write an audit workbook. Path outputs are replaced only after a complete write."""
    write_atomic(
        target, lambda stage: _write_workbook(stage, portfolio, results, source_hashes, scenario)
    )


def write_atomic(target: Path | BinaryIO, write: Callable[[Path | BinaryIO], None]) -> None:
    if not isinstance(target, Path):
        write(target)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(prefix=".saccr-", suffix=".xlsx", dir=target.parent, delete=False) as f:
        stage = Path(f.name)
    try:
        write(stage)
        stage.replace(target)
    finally:
        stage.unlink(missing_ok=True)


def write_study(target: Path | BinaryIO, sheets: Iterable[tuple[str, Iterable[Record]]]) -> None:
    """Stream ordered study tables to a file or in-memory dashboard download."""
    book = audit_workbook()
    for title, rows in sheets:
        write_sheet(book, title, rows)
    write_atomic(target, book.save)
