"""OMB Historical Tables, Table 8.4: federal outlays by Budget Enforcement Act
category (discretionary, mandatory, net interest) as a percent of GDP, by
fiscal year. Downloaded as Excel from whitehouse.gov; the file is renamed
with each budget, so its link is read from the Historical Tables page.
"""
from __future__ import annotations

import re
from io import BytesIO

import pandas as pd
import requests
import streamlit as st

from dashboard.config.series import OMB_HISTORICAL_TABLES_URL
from dashboard.config.settings import CACHE_TTL_SECONDS

# whitehouse.gov refuses requests without a browser-like User-Agent.
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}
TABLE_LINK = re.compile(r'href="([^"]*hist08z4[^"]*\.xlsx?)"', re.IGNORECASE)
# Column positions in Table 8.4 (header rows 1-4 name them).
COLUMNS = {"Total": 1, "Discretionary": 2, "Mandatory": 6, "Net interest": 14}


class OmbFetchError(RuntimeError):
    pass


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner="Loading OMB historical tables…")
def _download_table() -> bytes:
    try:
        page = requests.get(OMB_HISTORICAL_TABLES_URL, headers=HEADERS, timeout=30)
        page.raise_for_status()
        match = TABLE_LINK.search(page.text)
        if not match:
            raise OmbFetchError(f"No Table 8.4 (hist08z4) link found on {OMB_HISTORICAL_TABLES_URL}; the page may have changed.")
        resp = requests.get(match.group(1), headers=HEADERS, timeout=30)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise OmbFetchError(f"Error downloading OMB Historical Table 8.4: {exc}") from exc
    return resp.content


def outlays_by_category() -> tuple[dict[str, pd.Series], str | None]:
    """{"Discretionary", "Mandatory", "Net interest", "Total"}: % of GDP by
    fiscal year, dated at each fiscal year's Sep 30 end. Actual years only —
    the table's "estimate" rows are OMB projections and are dropped.
    """
    try:
        raw = _download_table()
        sheet = pd.read_excel(BytesIO(raw), header=None)
    except OmbFetchError as exc:
        return {}, str(exc)
    except Exception as exc:
        return {}, f"OMB Table 8.4 could not be read as a spreadsheet ({exc}); the file format may have changed."
    header = " ".join(str(v) for v in sheet.iloc[:5].to_numpy().ravel() if pd.notna(v))
    if "Discretionary" not in header or "Mandatory" not in header or sheet.shape[1] <= max(COLUMNS.values()):
        return {}, "OMB Table 8.4 columns not where expected; the table layout may have changed."
    years = pd.to_numeric(sheet[0], errors="coerce")  # "2026 estimate" and notes become NaN
    actual = sheet.loc[years.notna()]
    index = pd.to_datetime([f"{int(y)}-09-30" for y in years.dropna()])
    data = {
        name: pd.Series(pd.to_numeric(actual[col], errors="coerce").to_numpy(), index=index, name=name)
        for name, col in COLUMNS.items()
    }
    if data["Total"].dropna().empty:
        return {}, "OMB Table 8.4 had no actual-year rows."
    return data, None
