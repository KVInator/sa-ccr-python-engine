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

WORKSPACES = {
    "Portfolio Exposure": {"Overview": show_stresses, "Margin agreements": show_agreements},
    "Scenario Analysis": {
        "Portfolio stresses": show_stresses,
        "Valuation and attribution": show_attribution,
        "Instruments": show_instruments,
    },
    "Exposure Dynamics": {
        "Historical replay": show_history,
        "Monte Carlo exposure": show_simulation,
    },
    "Model Validation": {
        "Reference calculations": show_benchmarks,
        "Market study": show_market,
        "Empirical validation": show_flows,
    },
}


def main() -> None:
    st.set_page_config(page_title="Counterparty credit risk", layout="wide")
    st.sidebar.title("SA-CCR")
    section = st.sidebar.radio("Workspace", tuple(WORKSPACES))
    views = WORKSPACES[section]
    st.title(section)
    name = st.radio(
        "Analysis", tuple(views), horizontal=True, key=section, label_visibility="collapsed"
    )
    view = views[name]
    if view is show_stresses:
        show_stresses(stress=section == "Scenario Analysis")
    else:
        if view is not show_agreements:
            st.sidebar.info("Reference study · independent of your selected portfolio")
        view()


if __name__ == "__main__":
    main()
