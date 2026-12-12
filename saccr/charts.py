"""Altair exposure figures for interactive views and reproducible static output."""

from collections.abc import Sequence

import altair as alt

from .report import Record

INK = "#172A3A"
MUTED = "#4D6071"
TEAL = "#087E83"
BLUE = "#315C9B"
OCHRE = "#A34421"


def _style(chart: alt.LayerChart, title: str, subtitle: str, height: int) -> alt.LayerChart:
    return (
        chart.properties(
            title=alt.Title(title, subtitle=subtitle, anchor="start", offset=16),
            width=680,
            height=height,
            background="#FFFFFF",
            # Streamlit's responsive renderer treats padding as an object.
            padding={"left": 16, "top": 16, "right": 16, "bottom": 16},
        )
        .configure_view(stroke=None)
        .configure_axis(
            domain=False,
            labelColor=MUTED,
            titleColor=MUTED,
            labelFontSize=12,
            titleFontSize=12,
            ticks=False,
            gridColor="#E2EAF0",
            labelPadding=8,
        )
        .configure_title(color=INK, fontSize=18, subtitleColor=MUTED, subtitleFontSize=12)
        .configure_text(color=INK, fontSize=12, fontWeight="bold")
    )


def scenario_chart(rows: Sequence[Record], currency: str) -> alt.LayerChart:
    data = [row for row in rows if row["case"] != "Base"]
    values = [row["ead_change"] for row in data]
    low, high = min([0.0, *values]), max([0.0, *values])
    padding = (high - low) * 0.22 or 1.0
    x = alt.X(
        "ead_change:Q",
        title=f"Change in final EAD ({currency})",
        scale=alt.Scale(domain=[low - padding if low < 0 else 0, high + padding]),
        axis=alt.Axis(format=".3s"),
    )
    y = alt.Y(
        "assumption:N",
        title=None,
        sort=[row["assumption"] for row in data],
        axis=alt.Axis(grid=False, labelLimit=215),
    )
    base = alt.Chart(alt.Data(values=data)).encode(x=x, y=y)
    bars = base.mark_bar(size=25, cornerRadius=3).encode(
        color=alt.Color("case:N", scale=alt.Scale(range=[TEAL, BLUE]), legend=None),
        tooltip=[
            alt.Tooltip("assumption:N", title="Change applied"),
            alt.Tooltip("ead_change:Q", title=f"Δ EAD ({currency})", format="+,.2f"),
            alt.Tooltip("ead_change_rate:Q", title="Δ EAD (%)", format="+.2%"),
            alt.Tooltip("final_ead:Q", title=f"Final EAD ({currency})", format=",.2f"),
        ],
    )
    zero = alt.Chart(alt.Data(values=[{"zero": 0}])).mark_rule(color="#8798A6").encode(x="zero:Q")
    positive = base.transform_filter(alt.datum.ead_change >= 0).mark_text(align="left", dx=7)
    negative = base.transform_filter(alt.datum.ead_change < 0).mark_text(align="right", dx=-7)
    labels = alt.Text("ead_change:Q", format="+.4s")
    return _style(
        zero + bars + positive.encode(text=labels) + negative.encode(text=labels),
        "Exposure impact of two margin stresses",
        "Each stress is applied separately to the same base portfolio.",
        118,
    )


def concentration_chart(rows: Sequence[Record], currency: str, limit: int = 12) -> alt.LayerChart:
    data = list(rows[:limit])
    max_ead = max((row["final_ead"] for row in data), default=0) or 1
    base = alt.Chart(alt.Data(values=data)).encode(
        x=alt.X(
            "final_ead:Q",
            title=f"Final EAD ({currency})",
            axis=alt.Axis(format=".3s"),
            scale=alt.Scale(domain=[0, max_ead * 1.18]),
        ),
        y=alt.Y(
            "counterparty_id:N",
            title=None,
            sort=[row["counterparty_id"] for row in data],
            axis=alt.Axis(grid=False),
        ),
    )
    bars = base.mark_bar(size=15, cornerRadiusEnd=3, color=TEAL).encode(
        tooltip=[
            alt.Tooltip("counterparty_id:N", title="Counterparty"),
            alt.Tooltip("final_ead:Q", title=f"Final EAD ({currency})", format=",.2f"),
            alt.Tooltip("ead_share:Q", title="Portfolio share", format=".2%"),
            alt.Tooltip("netting_sets:Q", title="Netting sets"),
        ],
    )
    labels = (
        base.transform_filter("isValid(datum.ead_share)")
        .mark_text(align="left", dx=6)
        .encode(text=alt.Text("ead_share:Q", format=".1%"))
    )
    return _style(
        bars + labels,
        "Counterparty concentration",
        f"Highest {len(data)} by final EAD. Labels show share of portfolio EAD.",
        max(100, len(data) * 24),
    )


def _waterfall(
    rows: Sequence[Record], currency: str, *, title: str, subtitle: str, axis_title: str
) -> alt.LayerChart:
    low = min(0, *(min(row["start"], row["end"]) for row in rows))
    high = max(0, *(max(row["start"], row["end"]) for row in rows))
    span = high - low or 1
    base = (
        alt.Chart(alt.Data(values=list(rows)))
        .transform_calculate(
            amount="datum.end - datum.start",
            label_top="max(datum.start, datum.end)",
            label="datum.kind === 'Adjustment' ? format(datum.amount, '+.3s') : format(datum.amount, '.3s')",
        )
        .encode(
            x=alt.X(
                "step:N",
                sort=[row["step"] for row in rows],
                title=None,
                axis=alt.Axis(labelAngle=0),
            ),
        )
    )
    height = alt.Scale(domain=[low - 0.1 * span if low < 0 else 0, high + 0.22 * span])
    bars = base.mark_bar(size=37, cornerRadius=2).encode(
        y=alt.Y(
            "start:Q", title=f"{axis_title} ({currency})", axis=alt.Axis(format=".3s"), scale=height
        ),
        y2="end:Q",
        color=alt.Color(
            "kind:N",
            legend=None,
            scale=alt.Scale(
                domain=["Component", "Subtotal", "Adjustment", "Total"],
                range=[TEAL, "#637B8E", OCHRE, BLUE],
            ),
        ),
        tooltip=[
            alt.Tooltip("step:N", title="Calculation step"),
            alt.Tooltip("amount:Q", title=f"Amount ({currency})", format=",.2f"),
        ],
    )
    labels = base.mark_text(dy=-9).encode(y=alt.Y("label_top:Q", scale=height), text="label:N")
    return _style(bars + labels, title, subtitle, 225)


def bridge_chart(rows: Sequence[Record], currency: str) -> alt.LayerChart:
    return _waterfall(
        rows,
        currency,
        axis_title="Exposure",
        title="From RC and PFE to final exposure",
        subtitle="The first two bars show contributions after applying alpha. The cap can reduce their sum.",
    )


def collateral_bridge_chart(rows: Sequence[Record], currency: str) -> alt.LayerChart:
    return _waterfall(
        rows,
        currency,
        axis_title="Collateral",
        title="From gross collateral to recognised collateral",
        subtitle="Amounts are signed from the bank's perspective.",
    )


def collateral_comparison_chart(rows: Sequence[Record], currency: str) -> alt.LayerChart:
    base = alt.Chart(alt.Data(values=list(rows))).encode(
        x=alt.X(
            "final_ead:Q",
            axis=alt.Axis(format="~s", tickCount=7),
            title=f"Final EAD ({currency})",
            scale=alt.Scale(domain=[0, 1.18 * max(row["final_ead"] for row in rows)]),
        ),
        y=alt.Y("case:N", sort=[row["case"] for row in rows], title=None),
    )
    bars = base.mark_bar(color=TEAL, cornerRadiusEnd=3, size=21).encode(
        tooltip=[
            alt.Tooltip("case:N", title="Collateral"),
            alt.Tooltip("haircut:Q", title="Applied haircut", format=".2%"),
            alt.Tooltip("final_ead:Q", title=f"Final EAD ({currency})", format=",.2f"),
        ]
    )
    labels = base.mark_text(align="left", dx=7).encode(text=alt.Text("final_ead:Q", format=",.0f"))
    return _style(
        bars + labels,
        "Final EAD by collateral posted by the counterparty",
        "Same trade, mark and margin agreement in all three cases.",
        120,
    )


def agreement_chart(rows: Sequence[Record]) -> alt.LayerChart:
    """The matched presets have no binding caps, so scaled RC and PFE sum to EAD."""
    from .rules import ALPHA

    labels = [r["case"] for r in rows]
    data = alt.Data(
        values=[
            dict(case=r["case"], rc=ALPHA * r["rc"], pfe=ALPHA * r["pfe"], ead=r["ead"])
            for r in rows
        ]
    )
    base = alt.Chart(data).encode(
        y=alt.Y("case:N", sort=labels, title=None, axis=alt.Axis(labelLimit=220))
    )
    bars = (
        base.transform_fold(["rc", "pfe"], as_=["term", "amount"])
        .mark_bar(size=22)
        .encode(
            x=alt.X(
                "amount:Q",
                stack="zero",
                title="Exposure at default (USD)",
                axis=alt.Axis(format="~s"),
                scale=alt.Scale(domain=[0, max(r["ead"] for r in rows) * 1.22]),
            ),
            color=alt.Color(
                "term:N",
                scale=alt.Scale(domain=["rc", "pfe"], range=[BLUE, TEAL]),
                legend=alt.Legend(
                    orient="top",
                    title=None,
                    labelExpr="datum.label === 'rc' ? '1.4 × replacement cost' : '1.4 × potential future exposure'",
                ),
            ),
            order=alt.Order("term:N", sort="descending"),
            tooltip=[
                "case:N",
                alt.Tooltip("rc:Q", title="Scaled RC", format=",.2f"),
                alt.Tooltip("pfe:Q", title="Scaled PFE", format=",.2f"),
                alt.Tooltip("ead:Q", title="EAD", format=",.2f"),
            ],
        )
    )
    text = base.mark_text(align="left", dx=6).encode(
        x="ead:Q", text=alt.Text("ead:Q", format=",.0f")
    )
    return _style(
        bars + text,
        "How legal netting changes exposure",
        "Two USD swaps  ·  First four cases share one legal set  ·  Last three use separate legal sets",
        280,
    )
