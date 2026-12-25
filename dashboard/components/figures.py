"""Builds a chart's Plotly figure for one date range, without Streamlit, so
the Streamlit app and the static-site build draw identical charts.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import plotly.graph_objects as go

from dashboard.components.charts import (
    area_chart,
    dual_axis_chart,
    gap_fill_chart,
    multi_line_chart,
    sankey_chart,
    stacked_bar_chart,
)
from dashboard.data.recessions import load_recession_periods
from dashboard.utils.daterange import clip_to_range
from dashboard.utils.transforms import to_quarter_end

RECESSION_NOTE = "Shaded areas: NBER recessions."
CLIPPED_NOTE = "Y-axis clipped to the typical range, so extreme values run off-scale — switch on “Full y-range” to see them."


@dataclass
class LoadedChart:
    """A chart's data as its loader returns it. `data` is {label: series},
    or {"left": (label, series, unit), "right": (...)} for a dual-axis chart.
    """

    data: dict
    errors: dict[str, str | None]
    total_line: tuple[str, pd.Series] | None = None


def has_data(kind: str, loaded: LoadedChart) -> bool:
    if kind == "sankey":
        return bool(loaded.data)
    if kind == "dual":
        return any(not loaded.data[side][1].dropna().empty for side in ("left", "right"))
    return any(not series.dropna().empty for series in loaded.data.values())


def _clip(series: pd.Series, range_label: str, freq: str) -> pd.Series:
    clipped = clip_to_range(series, range_label)
    return to_quarter_end(clipped) if freq == "Q" else clipped


def _recession_periods_in_range(series_list: list[pd.Series]):
    """Recession periods overlapping the chart's already-clipped date
    range, each trimmed to that range. Plotly's add_vrect shapes count
    toward x-axis autorange, so a band reaching past the data — an
    unfiltered 1990-present list, or one recession that began before the
    chart's first point — would silently widen the x-axis to fit it.
    """
    non_empty = [series.dropna() for series in series_list if not series.dropna().empty]
    if not non_empty:
        return []
    lo = min(series.index.min() for series in non_empty)
    hi = max(series.index.max() for series in non_empty)
    return [
        (max(start, lo), min(end, hi))
        for start, end in load_recession_periods()
        if end > lo and start < hi
    ]


def _typical_y_range(series_list: list[pd.Series], include_zero: bool = False) -> tuple[float, float] | None:
    """A y-range covering the bulk of the data, or None when nothing is
    extreme enough to need one. Bounds are the quartiles +/- 4 IQRs — a
    robust spread that a run of outliers (e.g. the 2020 payroll/claims
    spike, which can be 10% of a 10-year window) can't drag outward the way
    a min/max or a percentile cut would.
    """
    parts = [series.dropna() for series in series_list if not series.dropna().empty]
    if not parts:
        return None
    values = pd.concat(parts)
    if len(values) < 8:
        return None
    q1, q3 = values.quantile(0.25), values.quantile(0.75)
    spread = q3 - q1
    if spread <= 0:
        return None
    lo, hi = q1 - 4 * spread, q3 + 4 * spread
    if values.min() >= lo and values.max() <= hi:
        return None
    lo, hi = max(lo, values.min()), min(hi, values.max())
    if include_zero:
        lo, hi = min(lo, 0), max(hi, 0)
    pad = 0.05 * (hi - lo)
    return lo - pad, hi + pad


def _notes(recession_periods: list, clipped: bool = False) -> list[str]:
    notes = [RECESSION_NOTE] if recession_periods else []
    if clipped:
        notes.append(CLIPPED_NOTE)
    return notes


def build_chart_figure(chart, loaded: LoadedChart, range_label: str, full_y: bool = False) -> tuple[go.Figure, list[str]]:
    """The figure for `chart` (a dashboard.sections.Chart) over one date
    range, plus its caption notes. full_y turns off the typical-range
    y-axis on charts that clip outliers. Call only when has_data() is true.
    """
    freq, opts = chart.freq, chart.options
    if chart.kind == "sankey":
        return _budget_sankey(loaded.data, **opts), []
    if chart.kind == "dual":
        left_label, left_series, left_unit = loaded.data["left"]
        right_label, right_series, right_unit = loaded.data["right"]
        left = (left_label, _clip(left_series, range_label, freq), left_unit)
        right = (right_label, _clip(right_series, range_label, freq), right_unit)
        recessions = _recession_periods_in_range([left[1], right[1]])
        fig = dual_axis_chart(left, right, freq, recession_periods=recessions, **opts)
        return fig, _notes(recessions)

    clipped = {label: _clip(series, range_label, freq) for label, series in loaded.data.items()}
    plotted = list(clipped.values())
    total = None
    if loaded.total_line is not None:
        total = (loaded.total_line[0], _clip(loaded.total_line[1], range_label, freq))
        plotted.append(total[1])
    recessions = _recession_periods_in_range(plotted)

    if chart.kind == "area":
        fig = area_chart(clipped, freq, chart.unit, recession_periods=recessions, **opts)
        return _fiscal_year_hover(fig, freq), _notes(recessions)
    if chart.kind == "gap":
        (upper_label, upper), (lower_label, lower) = clipped.items()
        fig = gap_fill_chart(upper_label, upper, lower_label, lower, freq, chart.unit, recession_periods=recessions, **opts)
        return fig, _notes(recessions)

    y_range = None
    if chart.clip_outliers and not full_y:
        y_range = _typical_y_range(plotted, include_zero=chart.kind == "bar")
    if chart.kind == "bar":
        fig = stacked_bar_chart(
            clipped, freq, chart.unit, total_line=total, recession_periods=recessions, y_range=y_range, **opts
        )
    else:
        fig = multi_line_chart(clipped, freq, chart.unit, recession_periods=recessions, y_range=y_range, **opts)
    return _fiscal_year_hover(fig, freq), _notes(recessions, clipped=y_range is not None)


def _fiscal_year_hover(fig: go.Figure, freq: str) -> go.Figure:
    """Fiscal-year points are dated Sep 30; label them "FY2025" on hover."""
    if freq == "FY":
        fig.update_xaxes(hoverformat="FY%Y")
    return fig


def _budget_sankey(flows: dict, center_label: str = "Federal spending") -> go.Figure:
    """Receipts by source plus the deficit (borrowing) flowing into spending
    by function, for one fiscal year. In a surplus year there is no
    borrowing inflow and the surplus shows as an outflow instead."""
    sources = dict(flows["receipts"])
    uses = dict(flows["outlays"])
    if flows["deficit"] > 0:
        sources["Borrowing (deficit)"] = flows["deficit"]
    elif flows["deficit"] < 0:
        uses["Surplus"] = -flows["deficit"]
    return sankey_chart(sources, uses, center_label=f"FY{flows['fiscal_year']} {center_label}")
