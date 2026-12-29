"""Explore portfolio exposure, independent margin stresses and netting-set calculations."""

from io import BytesIO

import pandas as pd
import streamlit as st

from saccr import InputError
from saccr.analytics.agreement_study import AgreementCase, AgreementRun, AgreementStudy
from saccr.analytics.collateral_study import CollateralCase, CollateralStudy, collateral_source
from saccr.analytics.demo import DEMO_SEED, demo_source
from saccr.analytics.instruments import InstrumentStudy
from saccr.analytics.market_study import MarketStudy
from saccr.analytics.scenarios import ExposureStudy, MarginShocks, Scenario, ScenarioRun
from saccr.reporting.charts import (
    agreement_chart,
    bridge_chart,
    collateral_bridge_chart,
    collateral_comparison_chart,
    concentration_chart,
    curve_chart,
    difference_chart,
    digital_chart,
    holdout_chart,
    scenario_chart,
    schedule_chart,
    stress_grid,
    swaption_chart,
)
from saccr.reporting.flow_charts import decision_chart, distribution_chart, drift_chart, model_chart
from saccr.reporting.io import (
    OPTIONAL_FILES,
    REQUIRED_FILES,
    LoadedPortfolio,
    parse_agreements,
    parse_portfolio,
)
from saccr.reporting.report import (
    collateral_rows,
    hedging_set_rows,
    schedule_rows,
    summary_rows,
    trade_component_rows,
)
from saccr.reporting.views import (
    asset_addon_rows,
    collateral_bridge,
    collateral_comparison_columns,
    collateral_item_columns,
    exposure_bridge,
    ranked_counterparties,
    scenario_rows,
)
from saccr.validation.benchmark import BenchmarkStudy
from saccr.validation.flow_study import FlowValidation


def settings() -> tuple[ExposureStudy, tuple[ScenarioRun, ...], str] | None:
    defaults = MarginShocks()
    with st.sidebar:
        st.header("Portfolio inputs")
        mode = st.radio(
            "Source", ("Published demo", "Collateral study", "Custom demo", "Upload portfolio")
        )
        with st.form("portfolio"):
            if mode == "Custom demo":
                counterparties = st.number_input("Counterparties", 1, 64, 12)
                trades = st.number_input("Trades per counterparty", 8, 64, 32)
                seed = st.number_input("Simulation seed", 0, 2**31 - 1, DEMO_SEED)
            elif mode == "Collateral study":
                case = st.selectbox(
                    "Collateral case",
                    tuple(CollateralCase),
                    index=2,
                    format_func=lambda item: item.label,
                )
                st.caption("One USD IRS and the same gross collateral in each case.")
            elif mode == "Upload portfolio":
                st.caption(f"Required files: {', '.join(REQUIRED_FILES)}.")
                st.caption(f"Optional inputs: {', '.join(OPTIONAL_FILES)}.")
                uploads = st.file_uploader(
                    "Portfolio files", type=["csv", "json"], accept_multiple_files=True
                )
            else:
                st.caption("4,096 trades · 64 counterparties · Seed 20261204")
            st.subheader("Independent stresses")
            days = st.number_input(
                "Extra MPOR (business days)", min_value=0, value=defaults.extra_mpor_days, step=1
            )
            retained = st.number_input(
                "Received VM retained (%)", 0.0, 100.0, float(defaults.received_vm_percent)
            )
            submitted = st.form_submit_button("Calculate exposure", type="primary", width="stretch")
        if submitted or "initialized" not in st.session_state:
            st.session_state.initialized = True
            st.session_state.pop("analysis", None)
            st.session_state.pop("audit", None)
            try:
                with st.spinner("Calculating exposures…"):
                    source: LoadedPortfolio
                    if mode == "Custom demo":
                        source = demo_source(seed, counterparties, trades)
                    elif mode == "Collateral study":
                        source = collateral_source(case)
                    elif mode == "Upload portfolio":
                        files = {upload.name: upload.getvalue() for upload in uploads}
                        if len(files) != len(uploads):
                            raise InputError("Portfolio filenames must be unique.")
                        source = parse_portfolio(files)
                    else:
                        source = demo_source()
                    study = ExposureStudy(source, MarginShocks(days, retained))
                    st.session_state.analysis = (study, study.compare(), mode)
            except InputError as exc:
                st.error(str(exc))
        return st.session_state.get("analysis")


def table(rows, columns=None, *, height="auto") -> None:
    st.dataframe(
        pd.DataFrame(list(rows)),
        hide_index=True,
        width="stretch",
        height=height,
        column_order=list(columns) if columns else None,
        column_config=columns,
    )


def show_portfolio(run: ScenarioRun, currency: str) -> None:
    rows = ranked_counterparties(run)
    st.altair_chart(concentration_chart(rows, currency), theme=None, width="stretch")
    table(
        rows,
        {
            "rank": "Rank",
            "counterparty_id": "Counterparty",
            "netting_sets": "Netting sets",
            "final_ead": st.column_config.NumberColumn(
                f"Final EAD ({currency})", format="localized"
            ),
            "ead_share": st.column_config.NumberColumn("Share of portfolio", format="percent"),
        },
        height=330,
    )
    with st.expander("Asset-class add-ons"):
        table(
            asset_addon_rows(run),
            {
                "asset_class": "Asset class",
                "addon": st.column_config.NumberColumn(
                    f"Pre-cap add-on ({currency})", format="localized"
                ),
            },
        )
        st.caption(
            "Sums of netting-set add-ons before applying the multiplier, alpha and EAD caps."
        )


def show_scenarios(runs: tuple[ScenarioRun, ...], currency: str, set_id: str | None = None) -> None:
    rows = scenario_rows(runs, netting_set_id=set_id)
    st.altair_chart(scenario_chart(rows, currency), theme=None, width="stretch")
    table(
        rows,
        {
            "case": "Case",
            "assumption": "Change applied",
            "replacement_cost": st.column_config.NumberColumn(
                f"Pre-cap RC ({currency})", format="localized"
            ),
            "pfe": st.column_config.NumberColumn(f"Pre-cap PFE ({currency})", format="localized"),
            "cap_adjustment": st.column_config.NumberColumn(
                f"Cap adjustment ({currency})", format="localized"
            ),
            "final_ead": st.column_config.NumberColumn(
                f"Final EAD ({currency})", format="localized"
            ),
            "ead_change": st.column_config.NumberColumn(f"Change ({currency})", format="localized"),
            "ead_change_rate": st.column_config.NumberColumn("Change (%)", format="percent"),
        },
    )
    if set_id is None:
        st.caption(
            "RC and PFE are summed across netting sets before applying caps. "
            "The cap adjustment is the sum of the reductions in EAD."
        )


def show_netting_sets(run: ScenarioRun, runs: tuple[ScenarioRun, ...], currency: str) -> None:
    ranking = ranked_counterparties(run)
    left, right = st.columns(2)
    cp_id = left.selectbox("Counterparty", [row["counterparty_id"] for row in ranking])
    results = sorted(
        (row for row in run.results if row.terms.counterparty_id == cp_id),
        key=lambda row: (-row.ead, row.terms.netting_set_id),
    )
    sets = {row.terms.netting_set_id: row for row in results}
    set_id = right.selectbox("Netting set", list(sets))
    row = sets[set_id]
    table(
        summary_rows(tuple(results)),
        {
            "netting_set_id": "Netting set",
            "margin": "Margin arrangement",
            "mpor_business_days": "Effective MPOR (business days)",
            "binding_cap": "Binding cap",
            "final_ead": st.column_config.NumberColumn(
                f"Final EAD ({currency})", format="localized"
            ),
        },
    )
    st.subheader(f"{set_id} · {run.scenario.label}")
    st.altair_chart(bridge_chart(exposure_bridge(row), currency), theme=None, width="stretch")
    summary = summary_rows((row,))[0]
    st.markdown("**Replacement cost inputs**")
    table(
        [
            {"Input": label, f"Amount ({currency})": summary[key]}
            for key, label in (
                ("market_value", "Market value"),
                ("vm", "Variation margin"),
                ("nica", "Net independent collateral amount"),
                ("collateral", "Net collateral"),
                ("threshold", "Threshold"),
                ("minimum_transfer", "Minimum transfer amount"),
                ("replacement_cost", "Replacement cost"),
            )
        ]
    )
    st.markdown("**Exposure components and caps**")
    table(
        [summary],
        {
            "aggregate_addon": f"Aggregate add-on ({currency})",
            "multiplier": "Multiplier",
            "pfe": f"PFE ({currency})",
            "ead_before_caps": f"Pre-cap EAD ({currency})",
            "unmargined_ead_ceiling": "Unmargined EAD ceiling",
            "premium_ceiling": "Premium ceiling",
            "cap_adjustment": "Cap adjustment",
            "final_ead": f"Final EAD ({currency})",
        },
    )
    if row.exposure.collateral_value.items:
        with st.expander("Collateral reconciliation", expanded=True):
            st.altair_chart(
                collateral_bridge_chart(collateral_bridge(row.exposure), currency),
                theme=None,
                width="stretch",
                height=290,
            )
            table(
                collateral_rows(row),
                formatted_collateral_columns(collateral_item_columns(currency)),
            )
            st.caption("The workbook includes both views and the original inventory hash.")
    with st.expander("Compare scenarios for this netting set"):
        show_scenarios(runs, currency, set_id)
    with st.expander("Hedging sets and trade components"):
        st.caption(f"Add-ons and effective notionals are in {currency}.")
        table(hedging_set_rows(row.exposure))
        table(
            trade_component_rows(row.exposure),
            {
                "trade_id": "Trade",
                "product": "Product",
                "component": "Component",
                "asset_class": "Asset class",
                "hedging_group": "Hedging set",
                "subset": "Subset",
                "risk_treatment": "Treatment",
                "supervisory_delta": "Supervisory delta",
                "maturity_factor": "Maturity factor",
                "effective_notional": "Effective notional",
            },
            height=300,
        )


def formatted_collateral_columns(columns: dict[str, str]) -> dict:
    return {
        key: st.column_config.NumberColumn(label, format="percent")
        if "haircut" in key
        else st.column_config.NumberColumn(label, format="localized")
        if key
        in (
            "gross",
            "recognised",
            "replacement_cost",
            "pfe",
            "final_ead",
            "ead_change",
            "signed_gross",
            "signed_adjusted",
        )
        else label
        for key, label in columns.items()
    }


def show_collateral_comparison(shocks: MarginShocks, scenario: Scenario, currency: str) -> None:
    report = CollateralStudy(shocks).rows(scenario)
    st.caption(
        "Synthetic USD interest-rate swap · Same mark, margin terms and gross collateral across cases."
    )
    st.altair_chart(
        collateral_comparison_chart(report, currency), theme=None, width="stretch", height=210
    )
    table(report, formatted_collateral_columns(collateral_comparison_columns(currency)))


def show_audit(study: ExposureStudy, run: ScenarioRun) -> None:
    st.subheader("Excel audit")
    st.caption(
        f"Full portfolio · {run.scenario.label}. Includes original input hashes and the shock."
    )
    if st.button("Prepare audit workbook"):
        with st.spinner("Building Excel workbook…"):
            output = BytesIO()
            study.write_audit(output, run)
            st.session_state.audit = (run.scenario, output.getvalue())
    prepared = st.session_state.get("audit")
    if prepared and prepared[0] is run.scenario:
        st.download_button(
            "Download audit workbook",
            prepared[1],
            f"sa-ccr-{run.scenario.value}-audit.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            on_click="ignore",
        )


def agreement_table(rows: list[dict]) -> None:
    labels = {
        "case": "Arrangement",
        "rc": "RC",
        "pfe": "PFE",
        "ead": "Final EAD",
        "vm": "VM",
        "nica": "NICA",
        "unit": "Calculation unit",
        "allocated": "Allocated C",
        "addon": "Add-on",
    }
    amounts = {
        "mark",
        "collateral",
        "rc",
        "pfe",
        "addon",
        "before_cap",
        "cap",
        "ead",
        "allocated",
        "vm",
        "nica",
        "net",
    }
    columns = {}
    for key in rows[0]:
        label = labels.get(key, key.replace("_", " ").capitalize())
        columns[key] = (
            st.column_config.NumberColumn(label, format="localized" if key in amounts else "%.6f")
            if key in amounts or key == "multiplier"
            else label
        )
    table(rows, columns)


def show_agreements() -> None:
    study = AgreementStudy()
    with st.sidebar:
        choice = st.selectbox(
            "Arrangement", [c.value for c in AgreementCase] + ["Upload agreements"], index=4
        )
        if choice == "Upload agreements":
            st.caption(
                "Upload the legal portfolio, agreements.csv, memberships.csv and optional agreement_collateral.csv."
            )
            uploads = st.file_uploader(
                "Agreement inputs", type=["csv", "json"], accept_multiple_files=True
            )
            if not uploads:
                return
            files = {f.name: f.getvalue() for f in uploads}
            try:
                if len(files) != len(uploads):
                    raise InputError("Portfolio filenames must be unique.")
                analysis = AgreementRun(parse_agreements(files))
            except InputError as exc:
                st.error(str(exc))
                return
        else:
            analysis = study.cases[AgreementCase(choice)]
    p = analysis.source.book.portfolio
    st.subheader(choice if choice != "Upload agreements" else "Uploaded agreement book")
    st.caption(
        f"{p.fx.as_of} · {p.fx.reporting_currency} · Signed marks and collateral from the bank’s perspective"
    )
    a, b, c = st.columns((2, 1, 1), border=True)
    a.metric("Final EAD", f"{p.fx.reporting_currency} {analysis.ead:,.2f}")
    b.metric("Legal sets", len(p.netting_sets))
    c.metric("VM agreements", len(analysis.source.book.agreements))
    detail, comparison = st.tabs(["Reconciliation", "Seven matched cases"])
    with detail:
        st.markdown("#### Exposure by calculation unit")
        agreement_table(analysis.units())
        st.markdown("#### PFE by MPOR group or legal set")
        agreement_table(analysis.groups())
        st.caption(
            "Within a legal set, groups use one multiplier. Shared agreements allocate collateral to legal sets for PFE only. Excess posting leaves allocations blank and sets every multiplier to one."
        )
        st.markdown("#### Trade coverage")
        agreement_table(analysis.coverage())
        st.markdown("#### Collateral by view")
        if balances := analysis.balances():
            agreement_table(balances)
        else:
            st.caption("No agreements cover these trades.")
        st.caption(
            "Cap balances are a separate valuation. Only actual balances enter the primary calculation."
        )
        data = BytesIO()
        analysis.write_audit(data)
        st.download_button(
            "Download agreement audit",
            data.getvalue(),
            "agreement-audit.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            on_click="ignore",
        )
    with comparison:
        st.caption("Synthetic benchmark · USD 12m pay-fixed and USD 4m receive-fixed · 1 year")
        st.altair_chart(agreement_chart(study.rows()), width="stretch", height=440, theme=None)
        agreement_table(
            [
                {key: r[key] for key in ("case", "collateral", "rc", "pfe", "ead")}
                for r in study.rows()
            ]
        )
        st.write(
            "The first two cases keep the hedge intact. Moving the receive-fixed swap to 20 business days separates the add-ons. Sharing VM across two legal sets also removes close-out netting."
        )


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
    data = BytesIO()
    study.write_audit(data)
    st.download_button(
        "Download benchmark audit",
        data.getvalue(),
        "benchmark.xlsx",
        on_click="ignore",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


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
    data = BytesIO()
    study.exposures.write_audit(data, study.exposures.base)
    st.download_button(
        "Download instrument audit",
        data.getvalue(),
        "instruments.xlsx",
        on_click="ignore",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def show_market():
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
    data = BytesIO()
    study.write_audit(data)
    st.download_button(
        "Download market audit",
        data.getvalue(),
        "market.xlsx",
        on_click="ignore",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def show_flows():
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
    output = BytesIO()
    study.write_audit(output)
    st.download_button(
        "Download validation audit",
        output.getvalue(),
        "flow-validation.xlsx",
        on_click="ignore",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def main() -> None:
    st.set_page_config(page_title="SA-CCR Exposure Explorer", layout="wide")
    st.title("SA-CCR Exposure Explorer")
    analysis_mode = st.sidebar.radio(
        "Analysis",
        (
            "Portfolio stresses",
            "Margin agreements",
            "Instruments",
            "Market study",
            "Empirical validation",
            "Validation",
        ),
    )
    if analysis_mode == "Empirical validation":
        show_flows()
        return
    if analysis_mode == "Market study":
        show_market()
        return
    if analysis_mode == "Instruments":
        show_instruments()
        return
    if analysis_mode == "Validation":
        show_benchmarks()
        return
    if analysis_mode == "Margin agreements":
        show_agreements()
        return
    st.write(
        "Compare margin stresses on a fixed derivatives book and trace EAD to individual netting sets."
    )
    analysis = settings()
    if analysis is None:
        return
    study, runs, mode = analysis
    fx = study.source.portfolio.fx
    currency = fx.reporting_currency
    st.caption(f"{mode} · Valuation date {fx.as_of} · Reporting currency {currency}")
    if mode in ("Published demo", "Custom demo"):
        st.caption(
            "Trade sizes and tenors are informed by public reports. Holdings, marks and margin terms are simulated."
        )
    choices = {run.scenario: run for run in runs}
    scenario = st.radio(
        "Explore case", tuple(Scenario), format_func=lambda case: case.label, horizontal=True
    )
    run = choices[scenario]
    ead_change = run.ead - study.base.ead
    a, b, c, d = st.columns((1.6, 1.6, 0.9, 0.9), border=True)
    a.metric("Final EAD", f"{currency} {run.ead:,.2f}")
    b.metric(
        "Change vs base", f"{currency} {ead_change:+,.2f}" if ead_change else f"{currency} 0.00"
    )
    c.metric("Original trades", f"{len(run.portfolio.trades):,}")
    d.metric("Netting sets", f"{len(run.results):,}")
    st.caption(run.assumption)
    labels = ("Portfolio", "Scenarios", "Netting sets", "Audit")
    if mode == "Collateral study":
        labels = (*labels, "Collateral comparison")
    portfolio, scenarios, netting, audit, *comparison = st.tabs(labels)
    with portfolio:
        show_portfolio(run, currency)
    with scenarios:
        show_scenarios(runs, currency)
    with netting:
        show_netting_sets(run, runs, currency)
    with audit:
        show_audit(study, run)
    if comparison:
        with comparison[0]:
            show_collateral_comparison(study.shocks, scenario, currency)


if __name__ == "__main__":
    main()
