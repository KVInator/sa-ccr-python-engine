"""Interactive review of the matched valuation experiment."""

import streamlit as st

from saccr.analytics.attribution import Attribution
from saccr.reporting.bridge import allocation, waterfall

from .common import download, table


def show_attribution():
    st.header("What moved exposure?")
    st.caption(
        "7–11 December 2026 · synthetic USD contracts and markets · same-day cash settlement"
    )
    frequency = st.radio("Business days between margin calls", [1, 2, 4], horizontal=True)
    study = Attribution(frequency)
    for col, label, r in zip(
        st.columns(3),
        ["Opening", "Frozen VM", "After calls"],
        [study.bridge[i] for i in (0, -2, -1)],
        strict=True,
    ):
        col.metric(label, f"${r['ead']:,.0f}")
    st.altair_chart(waterfall(study), theme=None, width="stretch")
    st.write(
        "The final bar for margin replaces opening cash with replayed balances. The preceding steps hold cash fixed."
    )
    table(study.bridge)
    st.subheader("How much does order matter?")
    st.altair_chart(allocation(study), theme=None, width="stretch")
    st.caption(
        "Shapley averages over all market orders. Standalone shocks overlap and need not sum to the market move."
    )
    table(study.effects)
    book = st.selectbox("Counterparty / netting set", ["A1", "A2", "B1", "B2"])
    for label, rows in [
        ("Supervisory components", study.sets),
        ("Trade marks", study.marks),
        ("Margin ledger", study.calls),
    ]:
        st.subheader(label)
        table([r for r in rows if r["book"] == book], height=300)
    download("Download attribution audit", "attribution.xlsx", study.write_audit)


def show_history():
    from saccr.analytics.history import HistoricalStudy
    from saccr.reporting.bridge import history_chart

    st.header("Historical exposure replay")
    st.caption("13 synthetic trades · observed market proxies · USD · daily calls on common dates")
    study = HistoricalStudy()
    lookup = {w["summary"]["start"]: w for w in study.windows}
    key = st.selectbox("Window start", list(lookup), index=1)
    w = lookup[key]
    st.altair_chart(history_chart(w), theme=None, width="stretch")
    st.write(
        "Frozen cash retains opening balances. Before call uses the previous balance. After call includes same-day settlement. A positive margin effect means the updated balance leaves more exposure than frozen cash."
    )
    table([{k: v for k, v in r.items() if k != "sha256"} for r in study.summary])
    st.subheader("Market attribution at closing maturities")
    table(w["effects"])
    st.caption(
        "Shapley allocates the joint move across seven market proxies. Lifecycle and cash are separate."
    )
    table(w["daily"], height=260)
    table(w["calls"], height=260)
    download("Download historical audit", "history.xlsx", study.write_audit)
