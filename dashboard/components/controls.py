"""Streamlit rendering of a dashboard section: title, KPI tiles, and a grid
of chart cards, each with its own range control and error surfacing.
"""
from __future__ import annotations

import streamlit as st

from dashboard.components.figures import build_chart_figure, has_data
from dashboard.components.kpi import kpi_row
from dashboard.config.sources import fred_source_caption
from dashboard.utils.daterange import range_control


class ChartGrid:
    """Lays chart sections out two to a row on wide screens (Streamlit
    stacks the columns on narrow ones). Usage: `with grid.cell(): ...`.
    """

    def __init__(self, columns: int = 2) -> None:
        self._columns = columns
        self._free: list = []

    def cell(self, full_width: bool = False):
        if full_width:
            self._free = []
            return st.container()
        if not self._free:
            self._free = list(st.columns(self._columns, gap="medium"))
        return self._free.pop(0)


def show_data_errors(errors: dict[str, str]) -> None:
    errors = {k: v for k, v in errors.items() if v}
    if errors:
        with st.expander(f"⚠️ {len(errors)} data source issue(s)", expanded=False):
            for label, err in errors.items():
                st.caption(f"**{label}**: {err}")


def show_source_caption(sources, notes: list[str] | None = None) -> None:
    parts = [fred_source_caption(list(sources))] if sources else []
    parts.extend(notes or [])
    if parts:
        st.caption(" ".join(parts))


def render_section(section) -> None:
    """Render a dashboard.sections.Section as a Streamlit page."""
    st.title(section.title)
    kpi_row(section.load_kpis())
    st.divider()
    grid = ChartGrid()
    for chart in section.charts:
        with grid.cell(full_width=chart.full_width):
            render_chart(chart)


# Each chart is a fragment: using its own controls re-renders just that
# chart instead of re-running the whole page.
@st.fragment
def render_chart(chart) -> None:
    loaded = chart.load()
    with st.container(border=True, height="stretch"):
        st.markdown(f"#### {chart.title}")
        if chart.description:
            st.caption(chart.description)
        range_label = range_control(chart.key, chart.ranges, chart.default_range) if chart.ranges else ""
        notes: list[str] = []
        if has_data(chart.kind, loaded):
            full_y = st.toggle("Full y-range", key=f"fullrange_{chart.key}") if chart.clip_outliers else False
            fig, notes = build_chart_figure(chart, loaded, range_label, full_y)
            st.plotly_chart(fig, width="stretch", key=f"fig_{chart.key}")
        else:
            st.info("No data available.")
        show_source_caption(chart.sources, notes)
        show_data_errors(loaded.errors)
