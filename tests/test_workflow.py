from collections import Counter
from io import BytesIO
from math import fsum

import pytest
from openpyxl import load_workbook

from saccr import InputError, SaccrEngine
from saccr.cli import main
from saccr.demo import generate_demo
from saccr.io import load_portfolio, write_portfolio
from saccr.report import export_workbook


def test_seeded_public_calibration_demo_and_csv_roundtrip(tmp_path):
    one = generate_demo(20261204, 8, 32)
    two = generate_demo(20261204, 8, 32)
    out1, out2 = tmp_path / "one", tmp_path / "two"
    write_portfolio(one, out1)
    write_portfolio(two, out2)
    parsed, rerun = load_portfolio(out1), load_portfolio(out2)
    assert parsed == rerun
    assert parsed.portfolio == one
    results = SaccrEngine().calculate(parsed.portfolio)
    assert len(one.trades) == 256
    assert len({r.terms.counterparty_id for r in results}) == 8
    assert len({trade.asset for trade in one.trades}) == 5
    assert Counter(row.binding_cap for row in results)["protection_seller_cap"] == 1
    assert Counter(row.binding_cap for row in results)["sold_option_zero"] == 1


def test_cli_and_workbook_reconcile_original_marks_and_schedules(tmp_path):
    folder = tmp_path / "book"
    output = tmp_path / "audit.xlsx"
    assert (
        main(
            [
                "demo",
                "--counterparties",
                "2",
                "--trades-per-counterparty",
                "32",
                "--output-dir",
                str(folder),
            ]
        )
        == 0
    )
    assert main(["calculate", "--portfolio", str(folder), "--output", str(output)]) == 0
    book = load_workbook(output, read_only=True)
    try:
        values = {name: list(book[name].values) for name in book.sheetnames}
    finally:
        book.close()
    run = dict(values["Run"][1:])
    totals = [dict(zip(values["Netting Sets"][0], row)) for row in values["Netting Sets"][1:]]
    trades = [dict(zip(values["Trades"][0], row)) for row in values["Trades"][1:]]
    assert run["portfolio_ead"] == pytest.approx(fsum(row["final_ead"] for row in totals))
    assert fsum(row["market_value"] for row in trades) == pytest.approx(
        fsum(row["market_value"] for row in totals)
    )
    assert {"trade_id", "notional", "start_years", "end_years"} <= set(values["Option Schedule"][0])
    assert {"trade_id", "amount", "paid"} <= set(values["Premium Payments"][0])
    assert sum(row["unmargined_ead_ceiling"] is not None for row in totals) > 0
    assert "sha256 trades.csv" in run


def test_malformed_csv_reports_file_and_line(tmp_path):
    folder = tmp_path / "book"
    write_portfolio(generate_demo(8, 1, 8), folder)
    p = folder / "netting_sets.csv"
    p.write_text(p.read_text().replace("False", "maybe", 1), encoding="utf-8")
    with pytest.raises(InputError, match=r"netting_sets\.csv:2: enforceable_netting"):
        load_portfolio(folder)


def test_workbook_treats_identifiers_as_text():
    from dataclasses import replace

    p = generate_demo(100, 1, 8)
    p = replace(p, trades=(*p.trades[:-1], replace(p.trades[-1], trade_id="=1+1")))
    results = SaccrEngine().calculate(p)
    buffer = BytesIO()
    export_workbook(buffer, p, results, {})
    buffer.seek(0)
    book = load_workbook(buffer, read_only=True)
    try:
        cell = list(book["Trades"])[-1][0]
        assert cell.value == "=1+1"
        assert cell.data_type == "s"
    finally:
        book.close()
