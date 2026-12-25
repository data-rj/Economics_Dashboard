"""Section-level data loaders: each function fetches raw FRED series, applies
the needed transform (YoY%, annualized rate, moving average, ratio, ...) over
the FULL available history, and returns a dict of {label: pd.Series} plus a
dict of {label: error_message}. Date-range clipping for display happens later
in the chart layer (components/controls.py) so moving averages / YoY math is
never computed on a pre-truncated window.
"""
from __future__ import annotations

import pandas as pd

from dashboard.config import series as s
from dashboard.data import omb, treasury
from dashboard.data.fred_client import safe_fetch_series
from dashboard.data.nowcasts import get_nyfed_nowcast
from dashboard.utils.formatting import kpi_period_label, latest_value_and_period
from dashboard.utils.transforms import (
    align_to_common_end,
    diff,
    drop_future,
    log_annualized_pct,
    moving_average,
    pct_of,
    period_annualized_pct,
    ratio,
    resample_mean,
    to_month_end,
    to_quarter_end,
    trailing_sum,
    trailing_time_average,
    window_annualized_pct,
    yoy_pct,
)

START = "1990-01-01"


def _fetch(series_id: str) -> tuple[pd.Series, str | None]:
    return safe_fetch_series(series_id, START)


def kpi_from_series(
    label: str,
    series: pd.Series,
    freq: str,
    unit: str,
    error: str | None,
    sub_metrics: list[tuple[str, pd.Series, str]] | None = None,
    favorable: str | None = None,
    status_fn: callable | None = None,
) -> dict:
    """Build one kpi_row() item from an already-transformed series — used
    to turn page-top KPI tiles out of the same data a page's charts fetch,
    without issuing any extra requests.

    Every tile carries the change from the previous observation (the last
    two non-null points of `series`).
    sub_metrics: extra (label, series, unit) lines shown under the main
    value, e.g. a longer moving-average alongside the headline figure. A
    sub-metric whose latest period differs from the headline's is tagged
    with its own period, so the tile never implies they describe the same
    month when they don't.
    favorable: "up" or "down" where one direction of change is plainly the
    good one (e.g. "down" for jobless claims) — colors the change arrow.
    Leave None for series where that would be an editorial call.
    status_fn: optional callable(value) -> {"text", "level"} | None —
    a qualitative status tag (e.g. "Severe Shortage") shown under the
    value, for series with a known interpretive threshold.
    """
    clean = series.dropna()
    value, period = latest_value_and_period(series, freq)
    item = {
        "label": label,
        "value": value,
        "unit": unit,
        "period": period,
        "error": error if value is None else None,
    }
    if sub_metrics:
        item["sub_metrics"] = []
        for sub_label, sub_series, sub_unit in sub_metrics:
            sub_clean = sub_series.dropna()
            sub_value = sub_clean.iloc[-1] if not sub_clean.empty else None
            sub_period = kpi_period_label(sub_clean.index[-1], freq) if not sub_clean.empty else None
            item["sub_metrics"].append(
                {
                    "label": sub_label,
                    "value": sub_value,
                    "unit": sub_unit,
                    "period": sub_period if sub_period != period else None,
                }
            )
    if len(clean) >= 2:
        item["delta"] = {
            "value": clean.iloc[-1] - clean.iloc[-2],
            "unit": unit,
            "freq": freq,
            "favorable": favorable,
        }
    if status_fn is not None and value is not None:
        status = status_fn(value)
        if status:
            item["status"] = status
    return item


# ---------------- Economic Overview ----------------

def load_gdp_kpis() -> list[dict]:
    real_gdp, e1 = _fetch(s.REAL_GDP)
    gdp_qoq, e2 = _fetch(s.GDP_QOQ_ANNUALIZED)
    gdpnow, e3 = _fetch(s.GDPNOW)
    nyfed_value, nyfed_period, e4 = get_nyfed_nowcast()

    items = [
        kpi_from_series("Real GDP YoY%", yoy_pct(real_gdp, "Q"), "Q", "pct", e1),
        kpi_from_series("GDP QoQ Annualized", gdp_qoq, "Q", "pct", e2),
        kpi_from_series("Atlanta Fed GDPNow", gdpnow, "Q", "pct", e3),
        {
            "label": "NY Fed Staff Nowcast",
            "value": nyfed_value,
            "unit": "pct",
            "period": nyfed_period,
            "error": e4 if nyfed_value is None else None,
        },
    ]
    return items


def load_gdp_growth_lines() -> tuple[dict[str, pd.Series], dict[str, str]]:
    real_gdp, e1 = _fetch(s.REAL_GDP)
    gdp_qoq, e2 = _fetch(s.GDP_QOQ_ANNUALIZED)
    data = {
        "Real GDP YoY%": yoy_pct(real_gdp, "Q"),
        "Real GDP QoQ Annualized": gdp_qoq,
    }
    errors = {"Real GDP YoY%": e1, "Real GDP QoQ Annualized": e2}
    return data, errors


def load_gdp_contributions() -> tuple[dict[str, pd.Series], dict[str, str]]:
    pce, e1 = _fetch(s.GDP_CONTRIB_PCE)
    inv, e2 = _fetch(s.GDP_CONTRIB_INVESTMENT)
    nx, e3 = _fetch(s.GDP_CONTRIB_NET_EXPORTS)
    gov, e4 = _fetch(s.GDP_CONTRIB_GOVERNMENT)
    data = {
        "Personal Consumption": pce,
        "Private Investment": inv,
        "Net Exports": nx,
        "Government": gov,
    }
    errors = {
        "Personal Consumption": e1,
        "Private Investment": e2,
        "Net Exports": e3,
        "Government": e4,
    }
    return data, errors


def load_gdp_actual_vs_potential() -> tuple[dict[str, pd.Series], dict[str, str]]:
    real_gdp, e1 = _fetch(s.REAL_GDP)
    potential, e2 = _fetch(s.GDP_POTENTIAL)
    real_yoy = yoy_pct(real_gdp, "Q")
    # Potential GDP is a smooth CBO projection with a value for the current
    # quarter already; Real GDP (actual) lags behind by the usual release
    # delay. Without aligning them, the two lines visibly end at different
    # quarters even though drop_future() already strips CBO's future years.
    potential_yoy = drop_future(yoy_pct(potential, "Q"))
    real_yoy, potential_yoy = align_to_common_end(real_yoy, potential_yoy)
    data = {
        "Real GDP (Actual) YoY%": real_yoy,
        "Potential GDP (CBO) YoY%": potential_yoy,
    }
    errors = {"Real GDP (Actual) YoY%": e1, "Potential GDP (CBO) YoY%": e2}
    return data, errors


# ---------------- Labor Market ----------------

# Labor-market-tightness reference bands: a widely-used read on the JOLTS
# Job Openings / Unemployed Persons ratio (the "V/U ratio").
TIGHTNESS_SEVERE_SHORTAGE = 1.2
TIGHTNESS_DETERIORATION = 0.8


def _labor_tightness_status(value: float) -> dict | None:
    if value > TIGHTNESS_SEVERE_SHORTAGE:
        return {"text": "Severe Shortage", "level": "warning"}
    if value < TIGHTNESS_DETERIORATION:
        return {"text": "Deteriorating", "level": "critical"}
    return {"text": "Balanced", "level": None}


def load_labor_kpis() -> list[dict]:
    unemployment_data, unemployment_errors = load_unemployment_rates()
    change, avg3, payrolls_err = load_payrolls_change()
    ahe_data, ahe_errors = load_avg_hourly_earnings()
    claims_data, claims_errors = load_jobless_claims()
    tightness_data, tightness_errors = load_labor_tightness_ratio()

    unrate_3mo_avg = moving_average(unemployment_data["Unemployment Rate (U-3)"], 3)

    raw_claims = claims_data["Initial Jobless Claims"]
    avg12wk = moving_average(raw_claims, 12)
    tightness_label = "Job Openings per Unemployed Worker"

    # AHE's own loader only returns derived (YoY% / 1-month-annualized)
    # series, not the raw level — re-fetch to build a 3-month-annualized
    # trend. This hits the cache (same series, same call already made
    # above), not a second network request.
    ahe_raw, ahe_raw_err = _fetch(s.AVG_HOURLY_EARNINGS)
    ahe_3mo_annualized = window_annualized_pct(ahe_raw, "M", 3)

    return [
        kpi_from_series(
            "Unemployment Rate (U-3)",
            unemployment_data["Unemployment Rate (U-3)"],
            "M",
            "pct",
            unemployment_errors["Unemployment Rate (U-3)"],
            sub_metrics=[("3-Mo Avg", unrate_3mo_avg, "pct")],
        ),
        kpi_from_series(
            "Payrolls, Monthly Change",
            change,
            "M",
            "thousands",
            payrolls_err,
            sub_metrics=[("3-Mo Avg", avg3, "thousands")],
        ),
        kpi_from_series(
            "Avg Hourly Earnings YoY%",
            ahe_data["Avg Hourly Earnings YoY%"],
            "M",
            "pct",
            ahe_errors["Avg Hourly Earnings YoY%"],
            sub_metrics=[("3-Mo Annualized", ahe_3mo_annualized, "pct")],
        ),
        kpi_from_series(
            "Initial Claims (4-Wk Avg)",
            claims_data["4-Week Moving Average"],
            "W",
            "thousands",
            claims_errors["4-Week Moving Average"],
            sub_metrics=[("12-Wk Avg", avg12wk, "thousands")],
            favorable="down",  # rising claims is unfavorable — arrow shown in red
        ),
        kpi_from_series(
            "Job Openings / Unemployed",
            tightness_data[tightness_label],
            "M",
            "ratio",
            tightness_errors[tightness_label],
            status_fn=_labor_tightness_status,
        ),
    ]


def load_unemployment_rates() -> tuple[dict[str, pd.Series], dict[str, str]]:
    unrate, e1 = _fetch(s.UNRATE)
    u6, e2 = _fetch(s.U6RATE)
    data = {
        "Unemployment Rate (U-3)": unrate,
        "Unemployment Rate (U-3) 3-Mo Avg": moving_average(unrate, 3),
        "Broader Unemployment (U-6)": u6,
        "Broader Unemployment (U-6) 3-Mo Avg": moving_average(u6, 3),
    }
    errors = {
        "Unemployment Rate (U-3)": e1,
        "Unemployment Rate (U-3) 3-Mo Avg": e1,
        "Broader Unemployment (U-6)": e2,
        "Broader Unemployment (U-6) 3-Mo Avg": e2,
    }
    return data, errors


def load_payrolls_change() -> tuple[pd.Series, pd.Series, str | None]:
    payems, e1 = _fetch(s.PAYEMS)
    change = diff(payems)
    avg3 = moving_average(change, 3)
    return change, avg3, e1


def load_survey_comparison() -> tuple[dict[str, pd.Series], dict[str, str]]:
    """Establishment survey (payrolls) vs. household survey employment,
    monthly change — the two surveys can diverge notably, and watching
    the gap is a standard cross-check on the headline payrolls number.
    """
    change, _avg3, e1 = load_payrolls_change()
    household, e2 = _fetch(s.HOUSEHOLD_EMPLOYMENT)
    household_change = diff(household)
    data = {
        "Nonfarm Payrolls (Establishment)": change,
        "Household Survey Employment": household_change,
    }
    return data, {
        "Nonfarm Payrolls (Establishment)": e1,
        "Household Survey Employment": e2,
    }


def load_avg_hourly_earnings() -> tuple[dict[str, pd.Series], dict[str, str]]:
    ahe, e1 = _fetch(s.AVG_HOURLY_EARNINGS)
    data = {
        "Avg Hourly Earnings YoY%": yoy_pct(ahe, "M"),
        "Avg Hourly Earnings, Monthly Annualized": period_annualized_pct(ahe, "M"),
    }
    return data, {k: e1 for k in data}


def load_jobless_claims() -> tuple[dict[str, pd.Series], dict[str, str]]:
    # FRED publishes ICSA/IC4WSA as a raw headcount (e.g. 225,000), not
    # pre-scaled to thousands like PAYEMS/JOLTS/housing are — divide so the
    # "thousands" unit formatter (which just appends "K") is correct.
    claims, e1 = _fetch(s.INITIAL_CLAIMS)
    avg4wk, e2 = _fetch(s.INITIAL_CLAIMS_4WK_AVG)
    claims = claims / 1000
    avg4wk = avg4wk / 1000
    return {"Initial Jobless Claims": claims, "4-Week Moving Average": avg4wk}, {
        "Initial Jobless Claims": e1,
        "4-Week Moving Average": e2,
    }


def load_labor_flows() -> tuple[dict[str, pd.Series], dict[str, str]]:
    """JOLTS openings, hires, quits and layoffs rates (as BLS publishes
    them) alongside 6-month annualized wage growth. JOLTS runs about a month
    behind the payroll survey, so every line is trimmed to the same last
    month.
    """
    fetched = {
        "Openings Rate": _fetch(s.JOLTS_OPENINGS_RATE),
        "Hires Rate": _fetch(s.JOLTS_HIRES_RATE),
        "Quits Rate": _fetch(s.JOLTS_QUITS_RATE),
        "Layoffs Rate": _fetch(s.JOLTS_LAYOFFS_RATE),
    }
    ahe, ahe_err = _fetch(s.AVG_HOURLY_EARNINGS)
    fetched["Wage Growth (6-Mo Annualized)"] = (window_annualized_pct(ahe, "M", 6), ahe_err)
    aligned = align_to_common_end(*(series for series, _ in fetched.values()))
    data = dict(zip(fetched, aligned))
    return data, {label: err for label, (_, err) in fetched.items()}


def load_labor_tightness_ratio() -> tuple[dict[str, pd.Series], dict[str, str]]:
    """JOLTS Job Openings / Unemployed Persons — the "V/U ratio" labor
    market tightness gauge. >1.2 is read as a severe shortage, <0.8 as
    deteriorating labor demand (see TIGHTNESS_* thresholds above).
    """
    openings, e1 = _fetch(s.JOLTS_OPENINGS)
    unemployed, e2 = _fetch(s.UNEMPLOYED_LEVEL)
    label = "Job Openings per Unemployed Worker"
    return {label: ratio(openings, unemployed)}, {label: e1 or e2}


def load_lfpr_by_age() -> tuple[dict[str, pd.Series], dict[str, str]]:
    total, e0 = _fetch(s.LFPR_TOTAL)
    y, e1 = _fetch(s.LFPR_16_19)
    prime, e2 = _fetch(s.LFPR_25_54)
    older, e3 = _fetch(s.LFPR_55_PLUS)
    data = {
        "Total": total,
        "Ages 16-19": y,
        "Ages 25-54 (Prime)": prime,
        "Ages 55+": older,
    }
    errors = {"Total": e0, "Ages 16-19": e1, "Ages 25-54 (Prime)": e2, "Ages 55+": e3}
    return data, errors


# ---------------- The Consumer ----------------

def load_consumer_kpis() -> list[dict]:
    pce_data, pce_errors = load_pce_income_savings()
    retail_data, retail_errors = load_retail_sales()
    dsr_data, dsr_errors = load_household_dsr()

    # load_pce_income_savings()/load_retail_sales() only return derived
    # (YoY%) series, not the raw levels — re-fetch for 3-month-annualized
    # trend sub-metrics. Hits the cache (same series already fetched
    # above), not a new network request.
    pce_raw, _pce_raw_err = _fetch(s.REAL_PCE)
    pce_3mo_annualized = window_annualized_pct(pce_raw, "M", 3)

    retail_raw, _retail_raw_err = _fetch(s.RETAIL_SALES)
    retail_3mo_annualized = window_annualized_pct(retail_raw, "M", 3)

    savings_3mo_avg = moving_average(pce_data["Personal Savings Rate"], 3)

    dsr_total = dsr_data["Total Debt Service Ratio"]
    dsr_yoy_change = diff(dsr_total, 4)  # quarterly series -> 4 periods = 1 year

    return [
        kpi_from_series(
            "Real PCE YoY%",
            pce_data["Real PCE YoY%"],
            "M",
            "pct",
            pce_errors["Real PCE YoY%"],
            sub_metrics=[("3-Mo Annualized", pce_3mo_annualized, "pct")],
        ),
        kpi_from_series(
            "Personal Savings Rate",
            pce_data["Personal Savings Rate"],
            "M",
            "pct",
            pce_errors["Personal Savings Rate"],
            sub_metrics=[("3-Mo Avg", savings_3mo_avg, "pct")],
        ),
        kpi_from_series(
            "Retail Sales YoY%",
            retail_data["Retail Sales YoY%"],
            "M",
            "pct",
            retail_errors["Retail Sales YoY%"],
            sub_metrics=[("3-Mo Annualized", retail_3mo_annualized, "pct")],
        ),
        kpi_from_series(
            "Household Debt Service Ratio",
            dsr_total,
            "Q",
            "pct",
            dsr_errors["Total Debt Service Ratio"],
            sub_metrics=[("YoY Change", dsr_yoy_change, "pp")],
        ),
    ]


def load_pce_income_savings() -> tuple[dict[str, pd.Series], dict[str, str]]:
    pce, e1 = _fetch(s.REAL_PCE)
    dpi, e2 = _fetch(s.REAL_DPI)
    savings, e3 = _fetch(s.PERSONAL_SAVINGS_RATE)
    data = {
        "Real PCE YoY%": yoy_pct(pce, "M"),
        "Real Disposable Income YoY%": yoy_pct(dpi, "M"),
        "Personal Savings Rate": savings,
    }
    return data, {"Real PCE YoY%": e1, "Real Disposable Income YoY%": e2, "Personal Savings Rate": e3}


def load_retail_sales() -> tuple[dict[str, pd.Series], dict[str, str]]:
    retail, e1 = _fetch(s.RETAIL_SALES)
    retail_ex_auto, e2 = _fetch(s.RETAIL_SALES_EX_AUTOS)
    pce_services, e3 = _fetch(s.PCE_SERVICES_REAL)
    data = {
        "Retail Sales YoY%": yoy_pct(retail, "M"),
        "Retail Sales ex-Autos YoY%": yoy_pct(retail_ex_auto, "M"),
        "PCE Services YoY%": yoy_pct(pce_services, "M"),
    }
    return data, {"Retail Sales YoY%": e1, "Retail Sales ex-Autos YoY%": e2, "PCE Services YoY%": e3}


def load_household_dsr() -> tuple[dict[str, pd.Series], dict[str, str]]:
    total, e1 = _fetch(s.HH_DSR_TOTAL)
    mortgage, e2 = _fetch(s.HH_DSR_MORTGAGE)
    non_mortgage, e3 = _fetch(s.HH_DSR_NON_MORTGAGE)
    data = {
        "Total Debt Service Ratio": total,
        "Mortgage Debt Service Ratio": mortgage,
        "Non-Mortgage Debt Service Ratio": non_mortgage,
    }
    return data, {
        "Total Debt Service Ratio": e1,
        "Mortgage Debt Service Ratio": e2,
        "Non-Mortgage Debt Service Ratio": e3,
    }


def load_delinquencies() -> tuple[dict[str, pd.Series], dict[str, str]]:
    broad, e1 = _fetch(s.DELINQ_CONSUMER_BROAD)
    mortgage, e2 = _fetch(s.DELINQ_MORTGAGE)
    cc, e3 = _fetch(s.DELINQ_CREDIT_CARD)
    data = {"Consumer Loans (Broad)": broad, "Mortgages": mortgage, "Credit Cards": cc}
    return data, {"Consumer Loans (Broad)": e1, "Mortgages": e2, "Credit Cards": e3}


# ---------------- Corporate America ----------------

def load_corporate_kpis() -> list[dict]:
    profits_data, profits_errors = load_corporate_profits_yoy()
    indpro_data, indpro_errors = load_industrial_production()

    capacity_label, capacity_series, capacity_unit = indpro_data["right"]

    # The underlying loaders only return derived (YoY%) series — re-fetch
    # raw levels for trend sub-metrics. Hits the cache (same series
    # already fetched above/elsewhere this run), not a new request.
    cp_raw, _cp_raw_err = _fetch(s.CORPORATE_PROFITS)
    cp_qoq_annualized = period_annualized_pct(cp_raw, "Q")

    indpro_raw, _indpro_raw_err = _fetch(s.INDUSTRIAL_PRODUCTION)
    indpro_3mo_annualized = window_annualized_pct(indpro_raw, "M", 3)

    capacity_3mo_avg = moving_average(capacity_series, 3)

    hy_spread, hy_err = _fetch(s.HIGH_YIELD_COMPOSITE_OAS)
    hy_3mo_avg = trailing_time_average(hy_spread, "90D")

    return [
        kpi_from_series(
            "Corporate Profits YoY%",
            profits_data["Corporate Profits YoY%"],
            "Q",
            "pct",
            profits_errors["Corporate Profits YoY%"],
            sub_metrics=[("QoQ Annualized", cp_qoq_annualized, "pct")],
        ),
        kpi_from_series(
            "Industrial Production YoY%",
            indpro_data["left"][1],
            "M",
            "pct",
            indpro_errors["Industrial Production YoY%"],
            sub_metrics=[("3-Mo Annualized", indpro_3mo_annualized, "pct")],
        ),
        kpi_from_series(
            capacity_label,
            capacity_series,
            "M",
            capacity_unit,
            indpro_errors["Capacity Utilization"],
            sub_metrics=[("3-Mo Avg", capacity_3mo_avg, "pct")],
        ),
        kpi_from_series(
            "High Yield Composite OAS Spread",
            hy_spread,
            "D",
            "rate",
            hy_err,
            sub_metrics=[("3-Mo Avg", hy_3mo_avg, "rate")],
        ),
    ]


def load_corporate_profits_yoy() -> tuple[dict[str, pd.Series], dict[str, str]]:
    cp, e1 = _fetch(s.CORPORATE_PROFITS)
    return {"Corporate Profits YoY%": yoy_pct(cp, "Q")}, {"Corporate Profits YoY%": e1}


def load_corporate_profits_share_gdp() -> tuple[dict[str, pd.Series], dict[str, str]]:
    cp, e1 = _fetch(s.CORPORATE_PROFITS)
    gdp, e2 = _fetch(s.GDP_NOMINAL)
    share = pct_of(cp, gdp)
    return {"Corporate Profits (% of GDP)": share}, {"Corporate Profits (% of GDP)": e1 or e2}


def load_industrial_production() -> tuple[dict[str, pd.Series], dict[str, str]]:
    indpro, e1 = _fetch(s.INDUSTRIAL_PRODUCTION)
    tcu, e2 = _fetch(s.CAPACITY_UTILIZATION)
    return {
        "left": ("Industrial Production YoY%", yoy_pct(indpro, "M"), "pct"),
        "right": ("Capacity Utilization", tcu, "pct"),
    }, {"Industrial Production YoY%": e1, "Capacity Utilization": e2}


def load_manufacturing_ratios() -> tuple[dict, dict[str, str]]:
    """New orders / inventories — a narrow (durable goods) and a broad
    (total manufacturing) read on whether demand is outrunning stock
    (restocking signal) or inventories are building up (overhang signal).
    Separate axes: the two ratios sit at different baseline levels (durable
    goods runs well below total manufacturing), so sharing one axis
    compressed the durable-goods line's visible movement.
    """
    dg_orders, e1 = _fetch(s.DURABLE_GOODS_NEW_ORDERS)
    dg_inventories, e2 = _fetch(s.DURABLE_GOODS_INVENTORIES)
    total_orders, e3 = _fetch(s.TOTAL_MFG_NEW_ORDERS)
    total_inventories, e4 = _fetch(s.TOTAL_MFG_INVENTORIES)
    data = {
        "left": ("Durable Goods: Orders / Inventories", ratio(dg_orders, dg_inventories), "ratio"),
        "right": ("Total Manufacturing: Orders / Inventories", ratio(total_orders, total_inventories), "ratio"),
    }
    errors = {
        "Durable Goods: Orders / Inventories": e1 or e2,
        "Total Manufacturing: Orders / Inventories": e3 or e4,
    }
    return data, errors


def load_bond_spreads() -> tuple[dict[str, pd.Series], dict[str, str]]:
    bbb, e1 = _fetch(s.BOND_SPREAD_BBB)
    bb, e2 = _fetch(s.BOND_SPREAD_BB)
    b, e3 = _fetch(s.BOND_SPREAD_B)
    ccc, e4 = _fetch(s.BOND_SPREAD_CCC)
    data = {"Baa/BBB": bbb, "Ba/BB": bb, "B": b, "CCC": ccc}
    return data, {"Baa/BBB": e1, "Ba/BB": e2, "B": e3, "CCC": e4}


def load_corporate_delinquency_chargeoff() -> tuple[dict[str, pd.Series], dict[str, str]]:
    delinq, e1 = _fetch(s.BUSINESS_LOAN_DELINQ)
    chargeoff, e2 = _fetch(s.BUSINESS_LOAN_CHARGEOFF)
    return {"Delinquency Rate": delinq, "Charge-Off Rate": chargeoff}, {
        "Delinquency Rate": e1,
        "Charge-Off Rate": e2,
    }


def load_bank_loan_allowance() -> tuple[dict, dict[str, str]]:
    """Total bank loan/lease growth vs. the loan-loss allowance banks hold
    against it. ALLACBW027SBOG is the Fed H.8 "LESS: Allowance for Credit
    Losses on Loans and Leases" reserve, not a loan balance — expressed as
    a % of TOTLL it reads as a loss-reserve coverage ratio.
    """
    loans, e1 = _fetch(s.TOTAL_BANK_LOANS_LEASES)
    allowance, e2 = _fetch(s.ALLOWANCE_CREDIT_LOSSES)
    return {
        "left": ("Total Bank Loans & Leases YoY%", yoy_pct(loans, "W"), "pct"),
        "right": ("Allowance for Credit Losses, % of Total Loans", pct_of(allowance, loans), "pct"),
    }, {"Total Bank Loans & Leases YoY%": e1, "Allowance for Credit Losses, % of Total Loans": e2}


# ---------------- Investment ----------------

def load_investment_kpis() -> list[dict]:
    fixed_data, fixed_errors = load_fixed_investment_yoy()
    housing_data, housing_errors = load_housing()
    inventory_data, inventory_errors = load_inventory_ratio()

    ratio_label, ratio_series, ratio_unit = inventory_data["right"]

    # load_fixed_investment_yoy() only returns derived (YoY%) series — the
    # QoQ-annualized sub-metric needs the raw levels. Hits the cache (same
    # series already fetched above), not a new network request.
    nonres_raw, _nonres_raw_err = _fetch(s.NONRESIDENTIAL_FIXED_INVESTMENT_REAL)
    nonres_qoq_annualized = period_annualized_pct(nonres_raw, "Q")

    res_raw, _res_raw_err = _fetch(s.RESIDENTIAL_FIXED_INVESTMENT_REAL)
    res_qoq_annualized = period_annualized_pct(res_raw, "Q")

    starts_3mo_avg = moving_average(housing_data["Housing Starts"], 3)
    inventory_ratio_3mo_avg = moving_average(ratio_series, 3)

    return [
        kpi_from_series(
            "Nonresidential Fixed Investment YoY%",
            fixed_data["Nonresidential Fixed Investment YoY%"],
            "Q",
            "pct",
            fixed_errors["Nonresidential Fixed Investment YoY%"],
            sub_metrics=[("QoQ Annualized", nonres_qoq_annualized, "pct")],
        ),
        kpi_from_series(
            "Residential Fixed Investment YoY%",
            fixed_data["Residential Fixed Investment YoY%"],
            "Q",
            "pct",
            fixed_errors["Residential Fixed Investment YoY%"],
            sub_metrics=[("QoQ Annualized", res_qoq_annualized, "pct")],
        ),
        kpi_from_series(
            "Housing Starts",
            housing_data["Housing Starts"],
            "M",
            "thousands",
            housing_errors["Housing Starts"],
            sub_metrics=[("3-Mo Avg", starts_3mo_avg, "thousands")],
        ),
        kpi_from_series(
            ratio_label,
            ratio_series,
            "M",
            ratio_unit,
            inventory_errors["Inventory-to-Sales Ratio"],
            sub_metrics=[("3-Mo Avg", inventory_ratio_3mo_avg, ratio_unit)],
        ),
    ]


def load_fixed_investment_yoy() -> tuple[dict[str, pd.Series], dict[str, str]]:
    nonres, e1 = _fetch(s.NONRESIDENTIAL_FIXED_INVESTMENT_REAL)
    res, e2 = _fetch(s.RESIDENTIAL_FIXED_INVESTMENT_REAL)
    data = {
        "Nonresidential Fixed Investment YoY%": yoy_pct(nonres, "Q"),
        "Residential Fixed Investment YoY%": yoy_pct(res, "Q"),
    }
    return data, {
        "Nonresidential Fixed Investment YoY%": e1,
        "Residential Fixed Investment YoY%": e2,
    }


def load_investment_contributions() -> tuple[dict[str, pd.Series], dict[str, str]]:
    structures, e1 = _fetch(s.INVESTMENT_CONTRIB_STRUCTURES)
    equipment, e2 = _fetch(s.INVESTMENT_CONTRIB_EQUIPMENT)
    ip, e3 = _fetch(s.INVESTMENT_CONTRIB_IP_PRODUCTS)
    data = {"Structures": structures, "Equipment": equipment, "Intellectual Property Products": ip}
    return data, {"Structures": e1, "Equipment": e2, "Intellectual Property Products": e3}


def load_housing() -> tuple[dict[str, pd.Series], dict[str, str]]:
    starts, e1 = _fetch(s.HOUSING_STARTS)
    permits, e2 = _fetch(s.HOUSING_PERMITS)
    return {"Housing Starts": starts, "Building Permits": permits}, {
        "Housing Starts": e1,
        "Building Permits": e2,
    }


def load_inventory_ratio() -> tuple[dict[str, pd.Series], dict[str, str]]:
    inv, e1 = _fetch(s.BUSINESS_INVENTORIES)
    ratio_series, e2 = _fetch(s.INVENTORY_SALES_RATIO)
    return {
        "left": ("Business Inventories YoY%", yoy_pct(inv, "M"), "pct"),
        "right": ("Inventory-to-Sales Ratio", ratio_series, "ratio"),
    }, {"Business Inventories YoY%": e1, "Inventory-to-Sales Ratio": e2}


# ---------------- Government ----------------

def load_government_kpis() -> list[dict]:
    gov_data, gov_errors = load_gov_consumption_yoy()
    debt_data, debt_errors = load_federal_debt_metrics()

    gov_raw, _gov_raw_err = _fetch(s.GOV_CONSUMPTION_INVESTMENT_REAL)
    gov_qoq_annualized = period_annualized_pct(gov_raw, "Q")

    deficit_pct, deficit_err = _deficit_share_of_gdp()
    deficit_yoy_change = diff(deficit_pct, 12)  # monthly series -> 12 periods = 1 year

    debt_label, debt_series, debt_unit = debt_data["left"]
    debt_yoy_change = diff(debt_series, 4)  # quarterly series -> 4 periods = 1 year

    return [
        kpi_from_series(
            "Gov't Consumption & Investment YoY%",
            gov_data["Gov't Consumption & Investment YoY%"],
            "Q",
            "pct",
            gov_errors["Gov't Consumption & Investment YoY%"],
            sub_metrics=[("QoQ Annualized", gov_qoq_annualized, "pct")],
        ),
        kpi_from_series(
            "Federal Deficit, % of GDP (12-Mo)",
            deficit_pct,
            "M",
            "pct",
            deficit_err,
            sub_metrics=[("YoY Change", deficit_yoy_change, "pp")],
        ),
        kpi_from_series(
            debt_label,
            debt_series,
            "Q",
            debt_unit,
            debt_errors[debt_label],
            sub_metrics=[("YoY Change", debt_yoy_change, "pp")],
        ),
    ]


def load_gov_consumption_yoy() -> tuple[dict[str, pd.Series], dict[str, str]]:
    gov, e1 = _fetch(s.GOV_CONSUMPTION_INVESTMENT_REAL)
    return {"Gov't Consumption & Investment YoY%": yoy_pct(gov, "Q")}, {
        "Gov't Consumption & Investment YoY%": e1
    }


def _ttm_share_of_gdp(monthly_millions: pd.Series) -> tuple[pd.Series, str | None]:
    """A monthly flow (millions of $, e.g. outlays) summed over the trailing
    12 months, as a percent of nominal GDP over the same 12 months, indexed
    by month start. GDP is quarterly at an annual rate, so each month takes
    its quarter's rate and 12 months of those are averaged. The result ends
    at the last month GDP covers, rather than dividing by a guessed GDP.
    """
    gdp, err = _fetch(s.GDP_NOMINAL)  # billions, SAAR
    flow = monthly_millions.dropna()
    if gdp.dropna().empty or flow.empty:
        return pd.Series(dtype=float), err
    gdp = gdp.dropna()
    months = pd.date_range(gdp.index.min(), gdp.index.max() + pd.DateOffset(months=2), freq="MS")
    gdp_monthly = gdp.reindex(months).ffill(limit=2)
    gdp_12m = gdp_monthly.rolling(12, min_periods=12).mean() * 1000  # millions of $ over 12 months
    flow_12m = trailing_sum(flow.asfreq("MS"), 12)
    return (flow_12m / gdp_12m * 100).dropna(), err


def _fiscal_shares() -> tuple[pd.Series, pd.Series, str | None]:
    """12-month receipts and outlays as % of GDP (Monthly Treasury Statement)."""
    receipts, e1 = _fetch(s.MTS_RECEIPTS)
    outlays, e2 = _fetch(s.MTS_OUTLAYS)
    receipts_pct, e3 = _ttm_share_of_gdp(receipts)
    outlays_pct, _ = _ttm_share_of_gdp(outlays)
    receipts_pct, outlays_pct = receipts_pct.align(outlays_pct, join="inner")
    return receipts_pct, outlays_pct, e1 or e2 or e3


def _deficit_share_of_gdp() -> tuple[pd.Series, str | None]:
    """12-month deficit as % of GDP (positive = deficit), dated at month end."""
    receipts_pct, outlays_pct, err = _fiscal_shares()
    return to_month_end(outlays_pct - receipts_pct), err


def load_fiscal_balance() -> tuple[dict[str, pd.Series], dict[str, str]]:
    """Outlays and receipts, 12-month sums as % of GDP, dated at month end."""
    receipts_pct, outlays_pct, err = _fiscal_shares()
    data = {"Outlays": to_month_end(outlays_pct), "Receipts": to_month_end(receipts_pct)}
    return data, {"Outlays": err, "Receipts": err}


def load_deficit_decomposition() -> tuple[dict[str, pd.Series], dict[str, str], tuple[str, pd.Series]]:
    """The 12-month deficit as % of GDP, split into net interest and the
    primary deficit (everything else: non-interest outlays minus receipts).
    Treasury's monthly net interest starts in Mar 2015, so this starts in
    early 2016.
    """
    receipts_pct, outlays_pct, err = _fiscal_shares()
    interest, interest_err = treasury.net_interest_monthly()
    interest_pct, _ = _ttm_share_of_gdp(interest)
    deficit_pct = outlays_pct - receipts_pct
    deficit_pct, interest_pct = deficit_pct.align(interest_pct, join="inner")
    data = {
        "Primary deficit": to_month_end(deficit_pct - interest_pct),
        "Net interest": to_month_end(interest_pct),
    }
    errors = {"Primary deficit": err, "Net interest": interest_err}
    return data, errors, ("Total deficit", to_month_end(deficit_pct))


def load_outlay_composition() -> tuple[dict[str, pd.Series], dict[str, str]]:
    """Mandatory, discretionary and net interest outlays as % of GDP by
    fiscal year (OMB Historical Table 8.4); the three add up to total outlays.
    """
    table, err = omb.outlays_by_category()
    labels = ["Mandatory", "Discretionary", "Net interest"]
    data = {label: table.get(label, pd.Series(dtype=float)) for label in labels}
    return data, {label: err for label in labels}


def load_fiscal_impulse() -> tuple[dict[str, pd.Series], dict[str, str]]:
    """The 12-month change in the deficit as % of GDP (positive = the deficit
    widened, i.e. fiscal stimulus), with real GDP growth and unemployment.
    All three end on the same month.
    """
    deficit_pct, e1 = _deficit_share_of_gdp()
    impulse = deficit_pct - deficit_pct.shift(12)  # regular monthly index from _ttm_share_of_gdp
    real_gdp, e2 = _fetch(s.REAL_GDP)
    unrate, e3 = _fetch(s.UNRATE)
    series = align_to_common_end(impulse, to_quarter_end(yoy_pct(real_gdp, "Q")), to_month_end(unrate))
    labels = ["Fiscal Impulse (Δ Deficit, % of GDP)", "Real GDP Growth (YoY)", "Unemployment Rate"]
    return dict(zip(labels, series)), dict(zip(labels, [e1, e2, e3]))


def load_budget_flows() -> tuple[dict, dict[str, str]]:
    """Receipts by source and outlays by function for the latest complete
    fiscal year (Treasury), for the budget-flow diagram."""
    flows, err = treasury.fiscal_year_flows()
    return flows or {}, {"Budget flows": err}


def load_federal_debt_metrics() -> tuple[dict, dict[str, str]]:
    """Debt held by the public (excludes intragovernmental holdings like the
    Social Security trust fund) as a share of GDP and of aggregate household
    net worth ("US wealth") — two different denominators for the same debt
    level, on separate axes since they sit at very different magnitudes
    (~95-100% of GDP vs. ~15-20% of wealth).
    """
    debt_pct_gdp, e1 = _fetch(s.FEDERAL_DEBT_PUBLIC_PCT_GDP)
    debt_level, e2 = _fetch(s.FEDERAL_DEBT_PUBLIC_LEVEL)
    net_worth, e3 = _fetch(s.HOUSEHOLD_NET_WORTH)
    debt_pct_wealth = pct_of(debt_level, net_worth)
    data = {
        "left": ("Publicly Held Federal Debt (% of GDP)", debt_pct_gdp, "pct"),
        "right": ("Publicly Held Federal Debt (% of US Wealth)", debt_pct_wealth, "pct"),
    }
    errors = {
        "Publicly Held Federal Debt (% of GDP)": e1,
        "Publicly Held Federal Debt (% of US Wealth)": e2 or e3,
    }
    return data, errors


# ---------------- Prices & Monetary Policy ----------------

def load_prices_kpis() -> list[dict]:
    cpi_data, cpi_errors = load_cpi()
    pce_data, pce_errors = load_pce_deflator()
    rates_data, rates_errors = load_interest_rates()

    # Re-fetch raw levels/rates for the sub-metrics below — hits the
    # fred_client's st.cache_data cache, not a new network request.
    cpi_raw, _cpi_raw_err = _fetch(s.CPI)
    cpi_3mo_annualized = window_annualized_pct(cpi_raw, "M", 3)

    core_pce_raw, _core_pce_raw_err = _fetch(s.CORE_PCE_DEFLATOR)
    core_pce_3mo_annualized = window_annualized_pct(core_pce_raw, "M", 3)

    ffr_raw, _ffr_raw_err = _fetch(s.FED_FUNDS_RATE_DAILY)
    ffr_3mo_avg = trailing_time_average(ffr_raw, "90D")

    spread_raw, _spread_raw_err = _fetch(s.TREASURY_10Y_2Y_SPREAD)
    spread_3mo_avg = trailing_time_average(spread_raw, "90D")

    return [
        kpi_from_series(
            "CPI YoY%",
            cpi_data["CPI YoY%"],
            "M",
            "pct",
            cpi_errors["CPI YoY%"],
            sub_metrics=[("3-Mo Annualized", cpi_3mo_annualized, "pct")],
        ),
        kpi_from_series(
            "Core PCE Deflator YoY%",
            pce_data["Core PCE Deflator YoY%"],
            "M",
            "pct",
            pce_errors["Core PCE Deflator YoY%"],
            sub_metrics=[("3-Mo Annualized", core_pce_3mo_annualized, "pct")],
        ),
        kpi_from_series(
            "Fed Funds Rate",
            rates_data["Fed Funds Rate (Weekly Avg)"],
            "W",
            "rate",
            rates_errors["Fed Funds Rate (Weekly Avg)"],
            sub_metrics=[("3-Mo Avg", ffr_3mo_avg, "rate")],
        ),
        kpi_from_series(
            "10Y-2Y Treasury Spread",
            rates_data["10Y-2Y Spread (Weekly Avg)"],
            "W",
            "rate",
            rates_errors["10Y-2Y Spread (Weekly Avg)"],
            sub_metrics=[("3-Mo Avg", spread_3mo_avg, "rate")],
        ),
    ]


def load_cpi() -> tuple[dict[str, pd.Series], dict[str, str]]:
    cpi, e1 = _fetch(s.CPI)
    core, e2 = _fetch(s.CORE_CPI)
    trimmed, e3 = _fetch(s.TRIMMED_MEAN_CPI)
    data = {
        "CPI YoY%": yoy_pct(cpi, "M"),
        "Core CPI YoY%": yoy_pct(core, "M"),
        "Trimmed Mean CPI YoY%": trimmed,
    }
    return data, {"CPI YoY%": e1, "Core CPI YoY%": e2, "Trimmed Mean CPI YoY%": e3}


def load_pce_deflator() -> tuple[dict[str, pd.Series], dict[str, str]]:
    pce, e1 = _fetch(s.PCE_DEFLATOR)
    core, e2 = _fetch(s.CORE_PCE_DEFLATOR)
    trimmed, e3 = _fetch(s.TRIMMED_MEAN_PCE)
    data = {
        "PCE Deflator YoY%": yoy_pct(pce, "M"),
        "Core PCE Deflator YoY%": yoy_pct(core, "M"),
        "Trimmed Mean PCE YoY%": trimmed,
    }
    return data, {"PCE Deflator YoY%": e1, "Core PCE Deflator YoY%": e2, "Trimmed Mean PCE YoY%": e3}


def load_breakeven_inflation() -> tuple[dict[str, pd.Series], dict[str, str]]:
    five_yr, e1 = _fetch(s.BREAKEVEN_5Y)
    ten_yr, e2 = _fetch(s.BREAKEVEN_10Y)
    data = {"5-Year Breakeven": five_yr, "10-Year Breakeven": ten_yr}
    return data, {"5-Year Breakeven": e1, "10-Year Breakeven": e2}


def load_interest_rates() -> tuple[dict[str, pd.Series], dict[str, str]]:
    ffr, e1 = _fetch(s.FED_FUNDS_RATE_DAILY)
    t10y, e2 = _fetch(s.TREASURY_10Y)
    spread, e3 = _fetch(s.TREASURY_10Y_2Y_SPREAD)
    data = {
        "Fed Funds Rate (Weekly Avg)": resample_mean(ffr, "W"),
        "10-Year Treasury (Weekly Avg)": resample_mean(t10y, "W"),
        "10Y-2Y Spread (Weekly Avg)": resample_mean(spread, "W"),
    }
    return data, {
        "Fed Funds Rate (Weekly Avg)": e1,
        "10-Year Treasury (Weekly Avg)": e2,
        "10Y-2Y Spread (Weekly Avg)": e3,
    }


IMPULSE_INFLATIONARY_BREAKOUT = 7.5
IMPULSE_DEFLATIONARY_COOLING = 1.5
IMPULSE_LABEL = "Monetary Impulse (2Q Annualized)"
CORE_PCE_6M_LABEL = "Core PCE (6-Mo Annualized)"


def load_monetary_impulse() -> tuple[dict[str, pd.Series], dict[str, str]]:
    """Quarterly monetary impulse vs. Core PCE inflation, at quarter-ends.

    Impulse = 200 * ln[(M2 * V)_q / (M2 * V)_{q-2}], the annualized
    two-quarter change in M2 times its velocity. Velocity (M2V) is only
    published quarterly, as nominal GDP / that quarter's AVERAGE M2, so M2
    is averaged over the quarter too — and a quarter counts only once all
    three months of M2 and its velocity are published.

    Core PCE is the six-month change to each quarter-end month (e.g. Sep vs.
    Mar), annualized the same way (200 * ln), so the two lines compare
    directly. Only quarters where both values exist are kept.
    """
    m2, e1 = _fetch(s.M2_MONEY_SUPPLY)
    velocity, e2 = _fetch(s.M2_VELOCITY)
    core_pce, e3 = _fetch(s.CORE_PCE_DEFLATOR)
    errors = {IMPULSE_LABEL: e1 or e2, CORE_PCE_6M_LABEL: e3}

    m2, velocity, core_pce = m2.dropna(), velocity.dropna(), core_pce.dropna()
    if m2.empty or velocity.empty or core_pce.empty:
        empty = pd.Series(dtype=float)
        return {IMPULSE_LABEL: empty, CORE_PCE_6M_LABEL: empty}, errors

    by_quarter = m2.resample("QS")
    m2_quarterly = by_quarter.mean()[by_quarter.count() == 3]
    # asfreq fills any skipped quarter/month with NaN so shift() steps back
    # by calendar periods, not rows.
    nominal_spending = (m2_quarterly * velocity).dropna().asfreq("QS")
    impulse = log_annualized_pct(nominal_spending, "Q", 2)

    core_pce_6m = log_annualized_pct(core_pce.asfreq("MS"), "M", 6)
    quarter_end_months = core_pce_6m[core_pce_6m.index.month % 3 == 0]
    core_pce_quarterly = quarter_end_months.set_axis(quarter_end_months.index.to_period("Q").start_time)

    both = pd.concat([impulse, core_pce_quarterly], axis=1, keys=[IMPULSE_LABEL, CORE_PCE_6M_LABEL]).dropna()
    return {label: both[label] for label in both.columns}, errors


def load_fed_balance_sheet() -> tuple[dict[str, pd.Series], dict[str, str]]:
    assets, e1 = _fetch(s.FED_TOTAL_ASSETS)
    return {"Fed Total Assets": assets / 1000}, {"Fed Total Assets": e1}  # millions -> billions
