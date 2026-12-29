"""Instruments and supporting evidence."""

import streamlit as st

from saccr.analytics.instruments import InstrumentStudy
from saccr.reporting.charts import (
    digital_chart,
    schedule_chart,
    swaption_chart,
)
from saccr.reporting.report import (
    schedule_rows,
    trade_component_rows,
)

from .common import download, table


def show_instruments() -> None:
    study = InstrumentStudy()
    st.subheader("Instrument comparison")
    st.caption(
        "15 synthetic USD trades · One unmargined set per trade · Zero marks and collateral · EAD equals 1.4 × add-on"
    )
    rows = study.rows()

    def comparison(prefixes: tuple[str, ...], fields: tuple[str, ...]) -> None:
        labels = {
            "case": "Instrument",
            "start": "First (yr)",
            "expiry": "Last (yr)",
            "end": "End (yr)",
            "notional": "Avg. principal",
            "delta": "Delta",
            "effective": "Effective notional",
            "addon": "Add-on",
            "ead": "EAD",
        }
        columns = {
            key: labels[key]
            if key == "case"
            else st.column_config.NumberColumn(
                labels[key], format="%.6f" if key == "delta" else "localized"
            )
            for key in fields
        }
        table([r for r in rows if r["case"].startswith(prefixes)], columns)

    principal, options, digitals = st.tabs(
        ["Notional schedules", "Exercise styles", "Asset digitals"]
    )
    with principal:
        periods = list(schedule_rows(study.portfolio))
        st.altair_chart(schedule_chart(periods), theme=None, width="stretch", height=320)
        comparison(("Swap ·", "CDS ·"), ("case", "notional", "effective", "addon", "ead"))
        st.write(
            "The three intervals carry weights of 20%, 40% and 40%. The two stepped profiles move EAD by −10% and +10% relative to level principal."
        )
        with st.expander("Inspect interval weights"):
            table(periods)
    with options:
        st.altair_chart(swaption_chart(rows), theme=None, width="stretch", height=330)
        comparison(("Swaption",), ("case", "start", "expiry", "end", "delta", "ead"))
        st.caption(
            "The Bermudan inherits the early swap start and the late option expiry. All three settle physically."
        )
        st.markdown("#### Equity calls")
        comparison(("Equity",), ("case", "delta", "effective", "ead"))
        st.caption(
            "The Asian call uses a supplied average of USD 90. All four use USD 100 per share for notional. Equal supervisory deltas do not imply equal market prices."
        )
    with digitals:
        kind = st.radio("Payoff", ("call", "put"), horizontal=True)
        st.altair_chart(
            digital_chart(study.payoff_rows(kind), kind), theme=None, width="stretch", height=390
        )
        comparison(("Asset digital",), ("case", "effective", "addon", "ead"))
        st.caption(
            "The exact payoff and collar agree outside USD 95–105. The cash leg alone receives the digital cap. Signed components offset before aggregation."
        )
        result = study.results[f"Asset digital · {kind.title()}"]
        table(
            trade_component_rows(result.exposure),
            {
                "component": "Component",
                "adjusted_notional": "Adjusted notional",
                "supervisory_delta": "Delta",
                "effective_notional": "Effective notional",
                "digital_effective_ceiling": "Digital ceiling",
            },
        )
    download(
        "Download instrument audit",
        "instruments.xlsx",
        lambda target: study.exposures.write_audit(target, study.exposures.base),
    )
