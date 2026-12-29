"""Validation and supporting evidence."""

import streamlit as st

from saccr.reporting.charts import (
    difference_chart,
    stress_grid,
)
from saccr.validation.benchmark import BenchmarkStudy

from .common import download, table


def show_benchmarks() -> None:
    study = BenchmarkStudy()
    st.subheader("Independent implementation comparison")
    st.caption(
        f"USD · Before caps · sa-ccr/sa-ccr-python at {study.revision[:9]} · Frozen reference, live engine"
    )
    for column, title, rows in zip(
        st.columns(3, border=True),
        ("CRE99 checks", "External cases", "External stages"),
        (study.published, study.summary, study.stages),
    ):
        column.metric(title, f"{sum(r['match'] for r in rows)} / {len(rows)}")
    gaps, grid, public, detail = st.tabs(
        ["Differences", "Stress grid", "Basel examples", "Stage audit"]
    )
    money = {
        key: st.column_config.NumberColumn(label, format="%.2f")
        for key, label in {
            "engine": "Engine",
            "external": "External",
            "difference": "Gap",
            "duration": "Duration",
            "aggregation": "Aggregation",
            "reference": "Published",
            "tolerance": "Tolerance",
        }.items()
    }
    with gaps:
        st.altair_chart(difference_chart(study.bridges), width="stretch", height=440, theme=None)
        table(study.bridges, {k: money.get(k, k.title()) for k in study.bridges[0]})
        st.write(
            "The external calculator uses the square root of maturity for short supervisory duration. Aligning duration changes the size of the hedge. The remaining gap comes from the cross-bucket terms."
        )
    with grid:
        st.altair_chart(stress_grid(study.family("Sweep")), width="stretch", height=455, theme=None)
        st.caption(
            "Offset pairs a seven-year payer with a two-year receiver. Parallel uses two payers. Both marks stay fixed. Negative VM is posted."
        )
        table(
            study.family("Sweep"),
            {
                k: money.get(k, k.upper())
                for k in ("case", "rc", "pfe", "engine", "external", "difference")
            },
            height=310,
        )
    with public:
        st.caption(
            "Published USD thousands converted to USD. RC must agree exactly. Add-on and EAD allow half the published rounding unit."
        )
        table(study.published, {k: money.get(k, k.title()) for k in study.published[0]}, height=570)
    with detail:
        names = [r["case"] for r in study.summary]
        case = st.selectbox("Portfolio", names, index=names.index("0.5y vs 4y"))
        st.caption(
            "Engine minus external. USD except for dimensionless deltas, maturity factors and multipliers. MF denotes maturity factor."
        )
        table(
            [r for r in study.stages if r["case"] == case],
            {
                "stage": "Stage",
                "engine": "Engine",
                "reference": "External",
                "difference": st.column_config.NumberColumn("Gap", format="%.4e"),
                "tolerance": st.column_config.NumberColumn("Tolerance", format="%.0e"),
                "match": "Within tolerance",
            },
            height=535,
        )
    download("Download benchmark audit", "benchmark.xlsx", study.write_audit)
