"""Empirical validation and supporting evidence."""

import streamlit as st

from saccr.reporting.flow_charts import decision_chart, distribution_chart, drift_chart, model_chart
from saccr.validation.flow_study import FlowValidation

from .common import download, table


def show_flows() -> None:
    study = FlowValidation()
    data = study.data
    st.header("Empirical validation")
    st.caption(
        "15 June to 15 December 2026 · 396 daily archives · reported transaction sizes in USD"
    )
    st.write(
        "Keep the conditional generator. The platform model had the lowest average distribution error during development, then missed both the size distribution and exposure by more on the two fresh days."
    )
    decision, rolling, distribution, investigation = st.tabs(
        ["Exposure retest", "Rolling drift", "Size distributions", "Platform mix"]
    )
    with decision:
        st.altair_chart(decision_chart(study), theme=None, width="stretch", height=330)
        st.caption(
            "Each reference uses 100 observed size quantiles on synthetic one-year EUR/USD forwards. Ten legal sets, trade directions, zero marks and zero collateral stay fixed."
        )
        table(
            study.exposures,
            {
                "period": "Window",
                "series": "Size source",
                "gross": st.column_config.NumberColumn("Gross USD", format="dollar"),
                "ead": st.column_config.NumberColumn("EAD USD", format="dollar"),
                "difference": st.column_config.NumberColumn("Δ USD", format="dollar"),
                "gap": st.column_config.NumberColumn("Gap", format="percent"),
            },
        )
    with rolling:
        st.altair_chart(drift_chart(study), theme=None, width="stretch", height=325)
        st.caption(
            "KS is the largest difference between cumulative shares. Small samples can move sharply. Inspect counts before interpreting shifts."
        )
        families = list(dict.fromkeys(r["family"] for r in data["rolling"]))
        family = st.selectbox("Sample", families, index=families.index("FX forwards"))
        table([r for r in data["rolling"] if r["family"] == family], height=310)
        with st.expander("Archive hashes and exclusions"):
            table(data["archives"], height=320)
    with distribution:
        a, b = st.columns(2)
        period = a.radio("Evaluation", ["Retest", "Replay"], horizontal=True)
        choices = study.models[1:]
        model = b.selectbox("Challenger", choices, index=choices.index(study.selected))
        st.caption(
            "Replay covers 30 November to 11 December. Retest uses 14–15 December after refitting. Log W₁ is the average distance between log size quantiles. Lower is closer."
        )
        table(
            study.comparison(period, model),
            {
                "model": "Generator",
                "observed": st.column_config.NumberColumn("Holdout USD", format="dollar"),
                "median": st.column_config.NumberColumn("Median USD", format="dollar"),
                "psi": "PSI",
                "ks": "KS",
                "wasserstein": "Log W₁",
                "ead": st.column_config.NumberColumn("EAD USD", format="dollar"),
            },
        )
        for metric in ("share", "cdf", "QQ"):
            st.altair_chart(
                distribution_chart(study, period, model, metric),
                theme=None,
                width="stretch",
                height=420,
            )
        st.altair_chart(model_chart(study, model), theme=None, width="stretch", height=370)
        st.caption(
            "Development averages across 20 weeks. Wins count weeks with lower log W₁ than Conditional."
        )
        table(data["ranking"])
    with investigation:
        lo, hi = data["interval"]
        st.write(
            f"FX median change, 95% day bootstrap interval from {lo:.1%} to {hi:.1%}. The reweighting below uses observed holdout shares for diagnosis only."
        )
        table(data["mix"])
        st.caption(
            "Minimum is the required number of fit observations per group. Medians below 20 observations are suppressed."
        )
        field = st.radio("Group by", ["platform", "currency"], horizontal=True)
        table([r for r in data["groups"] if r["dimension"] == field])
        st.subheader("Median bounds under missing sizes")
        table(data["sensitivity"])
    download("Download validation audit", "flow-validation.xlsx", study.write_audit)
