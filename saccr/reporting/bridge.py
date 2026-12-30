"""Connect sequential EAD levels and compare alternative market allocations."""

import altair as alt
import pandas as pd


def waterfall(study):
    rows = [
        dict(
            **r,
            start=r["ead"] - r["change"],
            end=r["ead"],
            color="Increase" if r["change"] > 0 else "Decrease",
        )
        for r in study.bridge
    ]
    rows[0].update(start=0, color="Total")
    rows.append(dict(stage="Closing", start=0, end=rows[-1]["end"], color="Total"))
    return (
        alt.Chart(pd.DataFrame(rows))
        .mark_bar()
        .encode(
            x=alt.X("stage:N", sort=None, title=None, axis=alt.Axis(labelAngle=-40)),
            y=alt.Y("start:Q", title="EAD (USD)", axis=alt.Axis(format="~s")),
            y2="end:Q",
            color=alt.Color(
                "color:N",
                scale=alt.Scale(
                    domain=["Total", "Increase", "Decrease"],
                    range=["#405878", "#bd5037", "#168474"],
                ),
                title=None,
            ),
            tooltip=[
                "stage:N",
                alt.Tooltip("end:Q", format=",.2f"),
                alt.Tooltip("change:Q", format="+,.2f"),
            ],
        )
        .properties(height=320, width=650)
    )


def allocation(study):
    return (
        alt.Chart(pd.DataFrame(study.effects).melt("factor"))
        .mark_bar()
        .encode(
            y=alt.Y("factor:N", sort=None, title=None),
            yOffset="variable:N",
            x=alt.X("value:Q", axis=alt.Axis(format="~s"), title="Change in EAD (USD)"),
            color=alt.Color("variable:N", title=None),
            tooltip=["factor", "variable", alt.Tooltip("value:Q", format="+,.2f")],
        )
        .properties(height=330, width=600)
    )
