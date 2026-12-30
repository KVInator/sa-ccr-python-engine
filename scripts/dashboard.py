"""Interactive exposure explorer. Launch with streamlit run scripts/dashboard.py."""

import streamlit as st

from saccr.dashboard.agreements import show_agreements
from saccr.dashboard.attribution import show_attribution, show_history
from saccr.dashboard.benchmarks import show_benchmarks
from saccr.dashboard.flows import show_flows
from saccr.dashboard.instruments import show_instruments
from saccr.dashboard.market import show_market
from saccr.dashboard.portfolio import show_stresses
from saccr.dashboard.simulation import show_simulation

PAGES = {
    "Portfolio stresses": show_stresses,
    "Valuation and attribution": show_attribution,
    "Historical replay": show_history,
    "Monte Carlo exposure": show_simulation,
    "Margin agreements": show_agreements,
    "Instruments": show_instruments,
    "Market study": show_market,
    "Empirical validation": show_flows,
    "Validation": show_benchmarks,
}


def main() -> None:
    st.set_page_config(page_title="SA-CCR Exposure Explorer", layout="wide")
    st.title("SA-CCR Exposure Explorer")
    page = st.sidebar.radio("Analysis", tuple(PAGES))
    st.sidebar.caption(
        "Synthetic holdings · public transaction summaries · frozen reference calculations"
    )
    PAGES[page]()


if __name__ == "__main__":
    main()
