"""Market study and supporting evidence."""

import streamlit as st

from saccr.analytics.market_study import MarketStudy
from saccr.reporting.charts import (
    curve_chart,
    holdout_chart,
)

from .common import download, table


def show_market() -> None:
    study = MarketStudy()
    flow = study.flow
    pricing = study.pricing
    st.header("Market study")
    st.caption(
        "Six reporting weeks • 2 November to 11 December 2026 • USD flow statistics and a separate EUR swap book"
    )
    left, middle, right = st.columns(3)
    left.metric("Public messages", f"{study.records:,}")
    middle.metric("Retained observations", f"{study.retained:,}")
    right.metric(
        "Numerical checks", f"{sum(r['match'] for r in study.checks)} / {len(study.checks)}"
    )
    fit, coverage, curves, checks = st.tabs(
        ["Holdout", "Coverage", "Swap valuations", "Numerical checks"]
    )
    percent = st.column_config.NumberColumn
    with fit:
        st.altair_chart(holdout_chart(flow.rows), theme=None, width="stretch", height=405)
        st.write(
            "The first four weeks determine the model. Each family gets 4,096 draws. FX size shifts sharply in the final two weeks despite a similar tenor mix."
        )
        table(
            flow.rows,
            {
                "family": "Family",
                "fit": "Fit",
                "holdout": "Holdout",
                "observed_usd": percent("Observed USD", format="localized"),
                "generated_usd": percent("Generated USD", format="localized"),
                "median_gap": percent("Median gap", format="percent"),
                "tenor_tv": percent("Tenor TV", format="percent"),
                "currency_tv": percent("Currency TV", format="percent"),
            },
        )
        st.caption(
            "Total variation (TV) measures the fraction of probability mass that must move to match the holdout. Lower is closer."
        )
    with coverage:
        family = st.selectbox("Product sample", [r["family"] for r in flow.rows])
        st.caption(
            "USD and remaining years at each percentile. Gap equals generated divided by observed holdout, less one."
        )
        table(
            [r for r in flow.quantiles if r["family"] == family],
            {
                "measure": "Unit",
                "percentile": "Percentile",
                "fit": "Fit",
                "holdout": "Holdout",
                "generated": "Generated",
                "gap": percent("Gap", format="percent"),
            },
        )
        table(
            [r for r in flow.coverage if r["family"] == family],
            {
                "dimension": "Breakdown",
                "category": "Group",
                "fit": "Fit",
                "holdout": "Holdout",
                "generated": "Generated",
                "holdout_share": percent("Observed", format="percent"),
                "generated_share": percent("Simulated", format="percent"),
            },
        )
        with st.expander("Daily archives and exclusion counts"):
            table(flow.reports(), height=350)
    with curves:
        st.altair_chart(curve_chart(pricing.rows), theme=None, width="stretch", height=345)
        st.write(
            "QuantLib reprices fixed contracts on three synthetic curves. Netting, collateral and add-ons stay fixed. All amounts below are EUR."
        )
        table(
            pricing.rows,
            {
                "rate": percent("Curve", format="percent"),
                "mark": "NPV",
                "rc": "RC",
                "addon": "Add-on",
                "pfe": "PFE",
                "ead": "EAD",
                "change": "vs 3%",
            },
        )
        rate = st.radio(
            "Inspect curve",
            [r["rate"] for r in pricing.rows],
            index=1,
            format_func=lambda x: f"{x:.0%}",
            horizontal=True,
        )
        table([r for r in pricing.sets if r["rate"] == rate])
        with st.expander("Trade values and discounted cash-flow checks"):
            table([r for r in pricing.marks if r["rate"] == rate])
    with checks:
        st.write(
            "Separate numerical implementation for 15 standalone fixtures. QuantLib price bumps check option sensitivities. Tolerances are USD 0.01 or 1e-8 for delta."
        )
        key = st.selectbox("Instrument", list(dict.fromkeys(r["case"] for r in study.checks)))
        table(
            [r for r in study.checks if r["case"] == key],
            {
                "stage": "Stage",
                "engine": "Engine",
                "reference": "Reference",
                "difference": percent("Gap", format="%.3e"),
                "bump_change": percent("Bump drift", format="%.3e"),
                "match": "Pass",
            },
        )
        st.caption("The Validation page covers a separate third-party SA-CCR comparison.")
    download("Download market audit", "market.xlsx", study.write_audit)
