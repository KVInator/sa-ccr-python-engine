"""Interactive viewer for the same portfolio and engine used by the CLI."""

from io import BytesIO
from math import fsum

import streamlit as st

from saccr import InputError, SaccrEngine
from saccr.demo import generate_demo
from saccr.domain import Asset
from saccr.io import parse_portfolio
from saccr.report import counterparty_rows, export_workbook, summary_rows

st.set_page_config(page_title="SA-CCR exposure", layout="wide")
st.title("SA-CCR exposure")
source = st.radio(
    "Portfolio source", ("Demonstration portfolio", "Upload a portfolio"), horizontal=True
)

with st.form("portfolio"):
    if source == "Demonstration portfolio":
        counterparties = st.number_input("Counterparties", min_value=1, max_value=64, value=12)
        trades_per = st.number_input("Trades per counterparty", min_value=8, max_value=64, value=32)
        seed = st.number_input("Simulation seed", min_value=0, max_value=2**31, value=20261204)
        st.caption(
            "DTCC-calibrated trade sizes and tenors with ECB FX rates. "
            "Trades, marks and collateral terms are simulated."
        )
    else:
        st.caption(
            "Select portfolio.json, fx_rates.csv, trades.csv and netting_sets.csv. "
            "Include option_periods.csv or premium_payments.csv when used."
        )
        uploads = st.file_uploader(
            "Portfolio files", type=("json", "csv"), accept_multiple_files=True
        )
    submitted = st.form_submit_button("Calculate exposure")

if submitted:
    st.session_state.pop("run", None)
    try:
        if source == "Demonstration portfolio":
            portfolio = generate_demo(seed, counterparties, trades_per)
            hashes = {}
        else:
            files = {file.name: file.getvalue() for file in uploads}
            if len(files) != len(uploads):
                raise InputError("input filenames must be unique")
            loaded = parse_portfolio(files)
            portfolio, hashes = loaded.portfolio, loaded.source_hashes
        results = SaccrEngine().calculate(portfolio)
        st.session_state.run = (portfolio, results, hashes)
    except InputError as exc:
        st.error(str(exc))

if "run" in st.session_state:
    portfolio, results, hashes = st.session_state.run
    fx = portfolio.fx
    ead = fsum(row.ead for row in results)
    st.caption(f"Valuation date {fx.as_of} · Reporting currency {fx.reporting_currency}")
    a, b, c = st.columns(3)
    a.metric("Portfolio EAD", f"{fx.reporting_currency} {ead:,.0f}")
    b.metric("Counterparties", len({row.terms.counterparty_id for row in results}))
    c.metric("Netting sets", len(results))
    overview, detail = st.tabs(["Portfolio", "Netting set"])
    with overview:
        st.subheader("Counterparty exposure")
        st.dataframe(counterparty_rows(results), hide_index=True)
        st.subheader("Pre-cap add-ons")
        st.bar_chart(
            {
                "asset_class": [asset.value for asset in Asset],
                "add_on": [
                    fsum(dict(row.exposure.asset_addons)[asset] for row in results)
                    for asset in Asset
                ],
            },
            x="asset_class",
            y="add_on",
        )
    with detail:
        sets = {r.terms.netting_set_id: r for r in results}
        selected = st.selectbox("Netting set", tuple(sets))
        row = sets[selected]
        st.dataframe(summary_rows((row,)), hide_index=True)
        st.subheader("Risk components")
        st.dataframe(
            [
                {
                    "trade_id": trade.trade_id,
                    "product": trade.product,
                    "component": trade.component,
                    "asset_class": trade.risk.hedge.asset.value,
                    "hedging_set": trade.risk.hedge.group,
                    "treatment": trade.risk.hedge.treatment,
                    "subset": trade.risk.subset,
                    "supervisory_delta": trade.supervisory_delta,
                    "effective_notional": trade.effective_notional,
                }
                for trade in row.exposure.trades
            ],
            hide_index=True,
        )
    if st.button("Prepare Excel audit"):
        output = BytesIO()
        export_workbook(output, portfolio, results, hashes)
        st.download_button("Download audit workbook", output.getvalue(), "sa-ccr-audit.xlsx")
