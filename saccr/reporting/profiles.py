"""Comparable exposure curves for identical market paths."""

import altair as alt
import pandas as pd


def exposure_chart(study, metric="ee"):
    title = {
        "ee": "Expected exposure",
        "effective_ee": "Effective expected exposure",
        "p95": "95th percentile",
        "p99": "99th percentile",
    }[metric]
    data = pd.DataFrame(study.profile)
    return (
        alt.Chart(data)
        .mark_line(strokeWidth=2.6)
        .encode(
            x=alt.X("day:Q", title="Business days from inception"),
            y=alt.Y(metric + ":Q", title=title + " (USD)", axis=alt.Axis(format="~s")),
            color=alt.Color(
                "case:N",
                scale=alt.Scale(
                    domain=["Gross", "Netted", "Daily VM", "10d gap"],
                    range=["#c25130", "#395697", "#00855d", "#a57719"],
                ),
                legend=alt.Legend(orient="top", title=None),
            ),
            tooltip=["case:N", "day:Q", alt.Tooltip(metric + ":Q", format=",.2f")],
        )
        .properties(width=650, height=295)
    )
