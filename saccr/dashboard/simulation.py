"""One-year simulation and paired exposure diagnostics."""

import streamlit as st

from saccr.analytics.monte_carlo import Simulation
from saccr.reporting.profiles import exposure_chart

from .common import download, table


@st.cache_data(max_entries=6)
def calculate(count, seed, independent):
    return Simulation(count, seed, independent)


def show_simulation():
    st.header("How much exposure survives margin?")
    st.caption(
        "One USD counterparty · four trades · 250 business days · historical shock estimates"
    )
    with st.form("paths"):
        left, right = st.columns(2)
        count = left.selectbox("Paths", [8192, 16384, 32768, 65536], index=2)
        seed = right.number_input("Seed", 0, 2147483647, 150)
        independent = st.checkbox("Remove factor correlations")
        st.form_submit_button("Run simulation")
    study = calculate(count, seed, independent)
    for col, row in zip(st.columns(3), study.benefits, strict=True):
        col.metric(row["effect"], f"${row['usd']:,.0f}")
    st.caption(
        "Mean reductions from netting and daily calls, then the increase from using cash ten days old."
    )
    metric = st.selectbox("Profile", ["ee", "effective_ee", "p95", "p99"])
    st.altair_chart(exposure_chart(study, metric), theme=None, width="stretch")
    st.write(
        "EPE averages daily positive exposure. Percentiles below use day 250. Supervisory PFE and EAD are inception calculations with different definitions."
    )
    table(study.summary)
    st.subheader("Sampling uncertainty")
    st.caption(
        "SE measures Monte Carlo uncertainty in EPE or paired differences. Nested path counts share draws."
    )
    table(study.benefits)
    table(study.convergence)
    st.subheader("Equity forward analytical check")
    table(study.validation)
    download("Download simulation audit", "simulation.xlsx", study.write_audit)
