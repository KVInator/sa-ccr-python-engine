"""Altair exposure figures for interactive views and reproducible static output."""

from collections.abc import Sequence

import altair as alt

from saccr.reporting.report import Record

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
    from saccr.core.rules import ALPHA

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


def difference_chart(rows: Sequence[Record]) -> alt.LayerChart:
    data = alt.Data(
        values=[
            {"case": r["case"], "component": label, "gap": r[key]}
            for r in rows
            for key, label in (
                ("duration", "Duration"),
                ("aggregation", "Aggregation"),
                ("difference", "Total gap"),
            )
        ]
    )
    order = ["Duration", "Aggregation", "Total gap"]
    base = alt.Chart(data).encode(
        y=alt.Y("case:N", title=None, sort=[r["case"] for r in rows]),
        yOffset=alt.YOffset("component:N", sort=order),
        x=alt.X(
            "gap:Q",
            title="Change in EAD (USD)",
            scale=alt.Scale(domain=[-15000, 24000]),
            axis=alt.Axis(format="~s"),
        ),
        tooltip=["case:N", "component:N", alt.Tooltip("gap:Q", format="+,.2f")],
    )
    bars = base.mark_bar(size=16).encode(
        color=alt.Color(
            "component:N",
            title=None,
            scale=alt.Scale(domain=order, range=[TEAL, OCHRE, INK]),
            legend=alt.Legend(orient="top"),
        )
    )
    positive = (
        base.transform_filter("datum.gap >= 0")
        .mark_text(align="left", dx=5)
        .encode(text=alt.Text("gap:Q", format=",.0f"))
    )
    negative = (
        base.transform_filter("datum.gap < 0")
        .mark_text(align="right", dx=-5)
        .encode(text=alt.Text("gap:Q", format=",.0f"))
    )
    zero = alt.Chart(alt.Data(values=[{"x": 0}])).mark_rule(color=MUTED).encode(x="x:Q")
    return _style(
        bars + zero + positive + negative,
        "Why the six-month swap changes the result",
        "Engine minus external EAD  ·  Align duration first, then change the bucket correlations",
        280,
    )


def stress_grid(rows: Sequence[Record]) -> alt.LayerChart:
    base = alt.Chart(
        alt.Data(values=[dict(r, band=f"{r['direction']} · {r['days']}d") for r in rows])
    ).encode(
        x=alt.X(
            "collateral:O",
            title="Signed cash VM (USD)",
            axis=alt.Axis(format=",", labelAngle=0),
            sort="ascending",
        ),
        y=alt.Y("band:N", title=None, sort=None),
        tooltip=[
            "direction:N",
            "days:Q",
            alt.Tooltip("collateral:Q", format=",.0f"),
            alt.Tooltip("engine:Q", format=",.2f", title="EAD"),
        ],
    )
    cells = base.mark_rect(stroke="white", strokeWidth=2).encode(
        color=alt.Color(
            "engine:Q", scale=alt.Scale(range=["#eaf5f2", "#087E83", "#142E4C"]), legend=None
        )
    )
    midpoint = (max(r["engine"] for r in rows) + min(r["engine"] for r in rows)) * 0.4
    labels = base.mark_text().encode(
        text=alt.Text("engine:Q", format=",.0f"),
        color=alt.condition(alt.datum.engine > midpoint, alt.value("white"), alt.value(INK)),
    )
    return _style(
        cells + labels,
        "Exposure under 40 matched margin stresses",
        "EAD in USD  ·  USD 80,000 net mark  ·  Rows vary hedge direction and MPOR in business days",
        300,
    )


def schedule_chart(rows: Sequence[Record]) -> alt.LayerChart:
    periods = [
        dict(
            r,
            profile=r["trade_id"].split(" · ")[1],
            mid=(r["start_years"] + r["end_years"]) / 2,
            label=f"{r['notional'] / 1e6:g}m",
        )
        for r in rows
        if r["trade_id"].startswith("Swap · ")
    ]
    base = alt.Chart(alt.Data(values=periods)).encode(
        y=alt.Y("profile:N", title=None, sort=["Amortising", "Level", "Accreting"]),
        tooltip=[
            "profile:N",
            "start_years:Q",
            "end_years:Q",
            alt.Tooltip("weight:Q", format=".0%"),
            alt.Tooltip("average_notional:Q", format=",.0f"),
        ],
    )
    bars = base.mark_rect(stroke="white", strokeWidth=3).encode(
        x=alt.X(
            "start_years:Q",
            title="Years from valuation",
            axis=alt.Axis(values=list(range(6)), format="d"),
        ),
        x2="end_years:Q",
        color=alt.Color(
            "notional:Q",
            legend=None,
            scale=alt.Scale(domain=[4e6, 8e6, 12e6], range=["#c2e4df", TEAL, INK]),
        ),
    )
    labels = base.mark_text().encode(
        x=alt.X("mid:Q", title="Years from valuation"),
        text="label:N",
        color=alt.condition(alt.datum.notional > 4e6, alt.value("white"), alt.value(INK)),
    )
    return _style(
        bars + labels,
        "Three paths with the same simple average",
        "Contractual USD principal  ·  Interval width determines the weight  ·  Identical paths for swaps and CDS",
        180,
    )


def swaption_chart(rows: Sequence[Record]) -> alt.LayerChart:
    cases = [
        dict(r, style=r["case"].split(" · ")[1], label=f"USD {r['ead']:,.0f}")
        for r in rows
        if r["case"].startswith("Swaption · ")
    ]
    base = alt.Chart(alt.Data(values=cases)).encode(
        y=alt.Y("style:N", sort=None, title=None),
        x=alt.X(
            "start:Q",
            title="Years from valuation",
            scale=alt.Scale(domain=[0, 7.6]),
            axis=alt.Axis(values=list(range(7))),
        ),
    )
    bars = base.mark_bar(size=22, color=TEAL).encode(
        x2="end:Q",
        tooltip=[
            "style:N",
            "start:Q",
            "expiry:Q",
            "end:Q",
            alt.Tooltip("delta:Q", format=".6f"),
            alt.Tooltip("ead:Q", format=",.2f"),
        ],
    )
    dots = base.mark_point(size=140, filled=True, color=OCHRE, stroke="white", opacity=1).encode(
        x="expiry:Q"
    )
    labels = base.mark_text(align="left", dx=9).encode(x="end:Q", text="label:N")
    return _style(
        bars + dots + labels,
        "The same last exercise can give different exposure",
        "Bars show the underlying swap interval   ·   Dots mark final exercise   ·   Labels show EAD",
        200,
    )


def digital_chart(rows: Sequence[Record], kind: str) -> alt.LayerChart:
    base = alt.Chart(alt.Data(values=list(rows))).encode(
        x=alt.X("price:Q", title="Terminal share price (USD)", scale=alt.Scale(zero=False)),
        tooltip=[
            alt.Tooltip("price:Q", format=".2f"),
            alt.Tooltip("exact:Q", format=",.0f"),
            alt.Tooltip("collar:Q", format=",.0f"),
        ],
    )
    axis = alt.Axis(format="~s")
    exact = base.mark_line(
        color=INK, strokeWidth=3, interpolate="step-before" if kind == "call" else "step-after"
    ).encode(y=alt.Y("exact:Q", title="Payoff (USD)", axis=axis))
    collar = base.mark_line(color=OCHRE, strokeDash=[7, 4], strokeWidth=2.5).encode(
        y=alt.Y("collar:Q", axis=axis)
    )
    return _style(
        exact + collar,
        f"Asset-or-nothing {kind} on 10,000 shares",
        "Solid payoff and dashed collar approximation   ·   Strike USD 100, collar USD 95 to 105",
        240,
    )


def holdout_chart(rows):
    base = alt.Chart(alt.Data(values=rows)).encode(
        y=alt.Y("family:N", sort="-x", title=None),
        x=alt.X(
            "median_gap:Q",
            axis=alt.Axis(format="+.0%"),
            title="Generated median / holdout median − 1",
            scale=alt.Scale(
                domain=[-0.45, max(2.65, max(r["median_gap"] for r in rows) * 1.25)], nice=False
            ),
        ),
        tooltip=[
            "family:N",
            alt.Tooltip("observed_usd:Q", format=",.0f"),
            alt.Tooltip("generated_usd:Q", format=",.0f"),
        ],
    )
    bars = base.mark_bar(size=18).encode(
        color=alt.condition(
            "datum.median_gap > 0.25 || datum.median_gap < -0.25", alt.value(OCHRE), alt.value(TEAL)
        )
    )
    labels = base.mark_text(dx=7, align="left").encode(text=alt.Text("median_gap:Q", format="+.1%"))
    zero = alt.Chart(alt.Data(values=[{}])).mark_rule(color=INK).encode(x=alt.datum(0))
    return _style(
        bars + zero + labels,
        "Where does the fitted sample miss?",
        "USD notional • orange marks absolute gaps above 25% • holdout 30 Nov to 11 Dec 2026",
        260,
    )


def curve_chart(rows):
    data = [
        dict(
            curve=f"{r['rate']:.0%}",
            component=k,
            value=r[field] * 1.4 / 1e6,
            order=i,
            total=r["ead"] / 1e6,
        )
        for r in rows
        for i, (k, field) in enumerate(
            (("Replacement cost", "rc"), ("Potential future exposure", "pfe"))
        )
    ]
    base = alt.Chart(alt.Data(values=data)).encode(y=alt.Y("curve:N", title="Flat curve"))
    bars = base.mark_bar(size=32).encode(
        x=alt.X(
            "value:Q", stack="zero", title="EAD (EUR millions)", scale=alt.Scale(domain=[0, 6.4])
        ),
        color=alt.Color(
            "component:N",
            scale=alt.Scale(
                domain=["Replacement cost", "Potential future exposure"], range=[BLUE, TEAL]
            ),
            legend=alt.Legend(title=None, orient="bottom"),
        ),
        order="order:Q",
        tooltip=["component:N", alt.Tooltip("value:Q", format=".3f")],
    )
    labels = (
        base.transform_filter("datum.order == 0")
        .mark_text(align="left", dx=7)
        .encode(x="total:Q", text=alt.Text("total:Q", format=".3f"))
    )
    return _style(
        bars + labels,
        "How much does the swap book move?",
        "24 synthetic EUR swaps • each component includes alpha of 1.4 • no binding caps",
        175,
    )
