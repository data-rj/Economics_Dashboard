"""U.S. Treasury Fiscal Data: Monthly Treasury Statement Table 9 (receipts by
source and outlays by function). Public API, no key. Amounts come in
dollars and are returned here in millions, matching the FRED MTS series.
"""
from __future__ import annotations

import pandas as pd
import requests
import streamlit as st

from dashboard.config.series import TREASURY_MTS_TABLE9_URL
from dashboard.config.settings import CACHE_TTL_SECONDS

FIELDS = "record_date,parent_id,classification_id,classification_desc,current_month_rcpt_outly_amt,current_fytd_rcpt_outly_amt,data_type_cd"


class TreasuryFetchError(RuntimeError):
    pass


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner="Loading Treasury budget data…")
def _query(filter_expr: str) -> pd.DataFrame:
    """All Table 9 rows matching a Fiscal Data filter expression."""
    rows: list[dict] = []
    page = 1
    while True:
        params = {"filter": filter_expr, "fields": FIELDS, "page[size]": 1000, "page[number]": page}
        try:
            resp = requests.get(TREASURY_MTS_TABLE9_URL, params=params, timeout=30)
        except requests.RequestException as exc:
            raise TreasuryFetchError(f"Network error fetching Treasury MTS Table 9: {exc}") from exc
        if resp.status_code != 200:
            raise TreasuryFetchError(f"Treasury MTS Table 9 request failed ({resp.status_code}): {resp.text[:200]}")
        body = resp.json()
        rows.extend(body.get("data", []))
        if page >= int(body.get("meta", {}).get("total-pages") or 1):
            break
        page += 1
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df["record_date"] = pd.to_datetime(df["record_date"])
    for col in ("current_month_rcpt_outly_amt", "current_fytd_rcpt_outly_amt"):
        df[col] = pd.to_numeric(df[col].replace("null", None), errors="coerce") / 1e6
    return df


def net_interest_monthly() -> tuple[pd.Series, str | None]:
    """Monthly federal net interest outlays (millions of dollars), indexed by
    the first day of each month like FRED's MTS series."""
    try:
        df = _query("classification_desc:eq:Net Interest")
    except TreasuryFetchError as exc:
        return pd.Series(dtype=float), str(exc)
    if df.empty:
        return pd.Series(dtype=float), "Treasury MTS Table 9 returned no Net Interest rows."
    series = df.set_index("record_date")["current_month_rcpt_outly_amt"].sort_index()
    series.index = series.index.to_period("M").to_timestamp()
    return series[~series.index.duplicated(keep="last")], None


# Receipt sources and outlay functions as Table 9 names them, grouped for the
# budget-flow diagram. Outlays not named here go to "Everything else".
RECEIPT_GROUPS = {
    "Individual income taxes": ["Individual Income Taxes"],
    "Payroll taxes": ["Employment and General Retirement", "Unemployment Insurance", "Other Retirement"],
    "Corporate income taxes": ["Corporation Income Taxes"],
    "Customs, excise & other": ["Customs Duties", "Excise Taxes", "Estate and Gift Taxes", "Miscellaneous Receipts"],
}
OUTLAY_GROUPS = {
    "Social Security": ["Social Security"],
    "Medicare": ["Medicare"],
    "Health (incl. Medicaid)": ["Health"],
    "Income security": ["Income Security"],
    "National defense": ["National Defense"],
    "Net interest": ["Net Interest"],
    "Veterans": ["Veterans Benefits and Services"],
}


def fiscal_year_flows() -> tuple[dict | None, str | None]:
    """Receipts by source and outlays by function for the latest complete
    fiscal year, in billions: {"fiscal_year", "receipts", "outlays",
    "deficit"} where receipts/outlays are {group: amount}."""
    try:
        latest = _query("classification_desc:eq:Net Interest")["record_date"].max()
        fy_end = pd.Timestamp(year=latest.year if latest.month >= 9 else latest.year - 1, month=9, day=30)
        df = _query(f"record_date:eq:{fy_end:%Y-%m-%d}")
    except (TreasuryFetchError, KeyError) as exc:
        return None, str(exc)
    if df.empty:
        return None, f"Treasury MTS Table 9 has no rows for fiscal year end {fy_end:%Y-%m-%d}."
    # Each section header ("Receipts", "Net Outlays") has a "Total" row as a child.
    section_ids = df.loc[df["data_type_cd"] == "S"].set_index("classification_desc")["classification_id"]
    totals = df.loc[df["data_type_cd"] == "T"].set_index("parent_id")["current_fytd_rcpt_outly_amt"] / 1000
    try:
        total_receipts = float(totals[section_ids["Receipts"]])
        total_outlays = float(totals[section_ids["Net Outlays"]])
    except KeyError:
        return None, "Treasury MTS Table 9 total rows not found; the table layout may have changed."
    detail = df.loc[df["data_type_cd"] == "D"].set_index("classification_desc")["current_fytd_rcpt_outly_amt"] / 1000
    missing = [n for names in list(RECEIPT_GROUPS.values()) + list(OUTLAY_GROUPS.values()) for n in names if n not in detail]
    if missing:
        return None, f"Treasury MTS Table 9 rows not found: {', '.join(missing)}; the table layout may have changed."
    receipts = {group: float(detail[names].sum()) for group, names in RECEIPT_GROUPS.items()}
    outlays = {group: float(detail[names].sum()) for group, names in OUTLAY_GROUPS.items()}
    outlays["Everything else"] = total_outlays - sum(outlays.values())
    return {
        "fiscal_year": fy_end.year,
        "receipts": receipts,
        "outlays": outlays,
        "total_receipts": total_receipts,
        "total_outlays": total_outlays,
        "deficit": total_outlays - total_receipts,
    }, None
