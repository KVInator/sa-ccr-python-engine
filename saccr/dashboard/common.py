"""Shared workbook downloads and table formatting."""

from collections.abc import Callable
from io import BytesIO

import pandas as pd
import streamlit as st


def download(label: str, filename: str, write: Callable[[BytesIO], None]) -> None:
    output = BytesIO()
    write(output)
    st.download_button(
        label,
        output.getvalue(),
        filename,
        on_click="ignore",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


def table(rows, columns=None, *, height="auto") -> None:
    st.dataframe(
        pd.DataFrame(list(rows)),
        hide_index=True,
        width="stretch",
        height=height,
        column_order=list(columns) if columns else None,
        column_config=columns,
    )
