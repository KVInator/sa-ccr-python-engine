"""Shared validation figures. Distribution charts use the same captured bins and ranks."""

import altair as alt

from saccr.reporting.charts import BLUE, INK, OCHRE, TEAL, _style
from saccr.validation.flow_study import FlowValidation


def decision_chart(study: FlowValidation):
    records = []
    for period in ("Replay", "Retest"):
        for row in study.comparison(period, study.selected):
            records.append(
                dict(group=period + "  /  " + row["model"], model=row["model"], gap=row["ead_gap"])
            )
    base = alt.Chart(alt.Data(values=records)).encode(
        y=alt.Y("group:N", sort=[r["group"] for r in records], title=None),
        x=alt.X(
            "gap:Q",
            title="Relative error in synthetic EAD",
            scale=alt.Scale(domain=[-0.41, 0.26], nice=False),
            axis=alt.Axis(format=".0%"),
        ),
    )
    bars = base.mark_bar(size=24).encode(
        color=alt.condition("datum.model == 'Conditional'", alt.value(BLUE), alt.value(TEAL))
    )
    zero = alt.Chart(alt.Data(values=[{}])).mark_rule(color=INK).encode(x=alt.datum(0))
    labels = base.mark_text(dx=alt.ExprRef(expr="datum.gap>0 ? 30 : -30")).encode(
        text=alt.Text("gap:Q", format="+.1%")
    )
    return _style(
        bars + labels + zero,
        "The platform model loses its advantage on fresh reports",
        "100 matched forwards • reference sizes from each holdout • replay 30 Nov–11 Dec • retest 14–15 Dec",
        190,
    )


def drift_chart(study: FlowValidation):
    records = [
        dict(week=r["first"][5:], **r)
        for r in study.data["rolling"]
        if r["period"] == "Development"
    ]
    base = alt.Chart(alt.Data(values=records)).encode(
        x=alt.X(
            "week:N", sort=None, title="First holdout day (2026)", axis=alt.Axis(labelAngle=-45)
        ),
        y=alt.Y("family:N", title=None),
        tooltip=["first:N", "family:N", "fit:Q", "holdout:Q", alt.Tooltip("ks:Q", format=".3f")],
    )
    cells = base.mark_rect(stroke="white").encode(
        color=alt.Color(
            "ks:Q",
            title="KS",
            scale=alt.Scale(range=["#EFF6FA", TEAL, "#123455"]),
            legend=alt.Legend(orient="bottom"),
        )
    )
    labels = base.mark_text(fontSize=10).encode(
        text=alt.Text("ks:Q", format=".2f"),
        color=alt.condition("datum.ks > 0.17", alt.value("white"), alt.value(INK)),
    )
    return _style(
        cells + labels,
        "How stable are reported transaction sizes?",
        "KS distance between 20 training days and the next five • darker cells indicate larger shifts",
        150,
    )


def model_chart(study: FlowValidation, model: str):
    rows = [
        r
        for r in study.data["scores"]
        if r["period"] == "Development" and r["model"] in (model, "Conditional")
    ]
    base = alt.Chart(alt.Data(values=rows)).encode(
        x=alt.X("first:T", axis=alt.Axis(format="%d %b"), title=None),
        y=alt.Y("wasserstein:Q", title="Log W₁"),
        color=alt.Color(
            "model:N",
            scale=alt.Scale(range=[BLUE, TEAL]),
            legend=alt.Legend(title=None, orient="bottom"),
        ),
    )
    return _style(
        base.mark_line()
        + base.mark_circle(size=50).encode(tooltip=["first:N", "model:N", "wasserstein:Q"]),
        "Rolling FX distribution error",
        "Each point compares 4,096 simulated sizes with five subsequent reporting days • lower is better",
        210,
    )


def distribution_chart(study: FlowValidation, period: str, model: str, metric: str):
    series = ["Observed", "Conditional", model]
    colors = alt.Color(
        "series:N",
        scale=alt.Scale(domain=series, range=[INK, BLUE, OCHRE]),
        legend=alt.Legend(title=None, orient="bottom"),
    )
    if metric == "QQ":
        ref = {r["percentile"]: r["usd"] for r in study.section("quantiles", period, "Observed")}
        rows = [
            dict(actual=ref[r["percentile"]], **r)
            for r in study.section("quantiles", period)
            if r["series"] in series
        ]
        base = alt.Chart(alt.Data(values=rows)).encode(
            x=alt.X(
                "actual:Q",
                title="Observed USD",
                scale=alt.Scale(type="log"),
                axis=alt.Axis(format="~s"),
            ),
            y=alt.Y(
                "usd:Q",
                title="Generated USD",
                scale=alt.Scale(type="log"),
                axis=alt.Axis(format="~s"),
            ),
            color=colors,
        )
        chart = base.transform_filter("datum.series == 'Observed'").mark_line(
            strokeDash=[4, 4]
        ) + base.transform_filter("datum.series != 'Observed'").mark_circle(size=24).encode(
            tooltip=["series:N", "percentile:Q", "actual:Q", "usd:Q"]
        )
        return _style(
            chart,
            period + " · FX quantile comparison",
            "Matched percentiles on log scales • dashed line indicates equality",
            260,
        )
    rows = [r for r in study.section("distributions", period) if r["series"] in series]
    base = alt.Chart(alt.Data(values=rows)).encode(
        x=alt.X("log_usd:Q", title="Log₁₀ USD size (bin centre)", scale=alt.Scale(zero=False)),
        y=alt.Y(
            metric + ":Q",
            axis=alt.Axis(format=".0%"),
            title="Cumulative share" if metric == "cdf" else "Share",
        ),
        color=colors,
    )
    return _style(
        base.mark_line(interpolate="step-after" if metric == "cdf" else "linear")
        + base.mark_point(size=14).encode(tooltip=["series:N", "log_usd:Q", "share:Q", "cdf:Q"]),
        period
        + " · "
        + ("Cumulative size distribution" if metric == "cdf" else "FX size distribution"),
        "Bins span 0.2 log units • endpoint bins include both outer tails respectively",
        225,
    )
