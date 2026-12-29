"""Margin agreements and supporting evidence."""

import streamlit as st

from saccr import InputError
from saccr.analytics.agreement_study import AgreementCase, AgreementRun, AgreementStudy
from saccr.reporting.charts import (
    agreement_chart,
)
from saccr.reporting.io import (
    parse_agreements,
)

from .common import download, table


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
        download("Download agreement audit", "agreement-audit.xlsx", analysis.write_audit)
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
