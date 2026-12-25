"""Every dashboard section: its KPI tiles and its charts, defined once and
read by both the Streamlit pages and the static-site build.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from dashboard.components.figures import LoadedChart
from dashboard.config import series as s
from dashboard.config.settings import STATUS
from dashboard.config.sources import MTS_TABLE_9, OMB_TABLE_8_4
from dashboard.data import loader
from dashboard.utils.daterange import ANNUAL_DEFAULT_RANGE, ANNUAL_RANGES, DEFAULT_RANGE, STANDARD_RANGES
from dashboard.utils.transforms import net_total


@dataclass
class Chart:
    key: str
    title: str
    kind: str  # "line" | "bar" | "dual" | "area" | "gap" | "sankey"
    load: Callable[[], LoadedChart]
    freq: str
    unit: str | None = None  # not used by "dual", whose sides carry their own units
    description: str | None = None
    sources: tuple[str, ...] = ()
    full_width: bool = False
    clip_outliers: bool = False
    options: dict = field(default_factory=dict)  # passed to the chart builder
    ranges: tuple[str, ...] = STANDARD_RANGES  # range buttons; () for a single-period chart
    default_range: str = DEFAULT_RANGE  # used when the "all charts" range isn't in `ranges`


@dataclass
class Section:
    slug: str
    title: str
    icon: str
    view_file: str
    load_kpis: Callable[[], list[dict]]
    charts: list[Chart]


def _plain(load_fn) -> Callable[[], LoadedChart]:
    return lambda: LoadedChart(*load_fn())


def _with_net_total(load_fn, total_label: str) -> Callable[[], LoadedChart]:
    def load() -> LoadedChart:
        data, errors = load_fn()
        return LoadedChart(data, errors, (total_label, net_total(data.values())))

    return load


def _payrolls() -> LoadedChart:
    change, avg3, err = loader.load_payrolls_change()
    return LoadedChart({"Monthly Change": change}, {"Monthly Change": err}, ("3-Month Moving Average", avg3))


def _deficit_decomposition() -> LoadedChart:
    data, errors, total = loader.load_deficit_decomposition()
    return LoadedChart(data, errors, total)


OVERVIEW = Section(
    slug="economic-overview",
    title="Economic Overview",
    icon="📈",
    view_file="views/1_Economic_Overview.py",
    load_kpis=loader.load_gdp_kpis,
    charts=[
        Chart(
            key="gdp_growth",
            title="Real GDP Growth",
            kind="line",
            load=_plain(loader.load_gdp_growth_lines),
            freq="Q",
            unit="pct",
            description="Year-over-year and quarterly annualized real GDP growth.",
            sources=(s.REAL_GDP, s.GDP_QOQ_ANNUALIZED),
            options=dict(zero_line=True, y_title="% change"),
        ),
        Chart(
            key="gdp_vs_potential",
            title="Real GDP: Actual vs. Potential (CBO)",
            kind="line",
            load=_plain(loader.load_gdp_actual_vs_potential),
            freq="Q",
            unit="pct",
            description="Year-over-year growth. Potential GDP excludes CBO forecast periods.",
            sources=(s.REAL_GDP, s.GDP_POTENTIAL),
            options=dict(zero_line=True, y_title="YoY % change"),
        ),
        Chart(
            key="gdp_contrib",
            title="GDP Growth Contribution by Component",
            kind="bar",
            load=_with_net_total(loader.load_gdp_contributions, "Total: Real GDP Growth"),
            freq="Q",
            unit="pp",
            description="Contribution to quarterly annualized real GDP growth, percentage points. "
            "The dotted line is their sum — total real GDP growth.",
            sources=(s.GDP_CONTRIB_PCE, s.GDP_CONTRIB_INVESTMENT, s.GDP_CONTRIB_NET_EXPORTS, s.GDP_CONTRIB_GOVERNMENT),
            full_width=True,
            options=dict(y_title="Percentage points"),
        ),
    ],
)

LABOR = Section(
    slug="labor-market",
    title="Labor Market",
    icon="👷",
    view_file="views/2_Labor_Market.py",
    load_kpis=loader.load_labor_kpis,
    charts=[
        Chart(
            key="unemployment",
            title="Unemployment Rate: U-3 vs. U-6",
            kind="line",
            load=_plain(loader.load_unemployment_rates),
            freq="M",
            unit="pct",
            description="Dashed lines are 3-month moving averages.",
            sources=(s.UNRATE, s.U6RATE),
            options=dict(
                y_title="%",
                derived={
                    "Unemployment Rate (U-3) 3-Mo Avg": "Unemployment Rate (U-3)",
                    "Broader Unemployment (U-6) 3-Mo Avg": "Broader Unemployment (U-6)",
                },
            ),
        ),
        Chart(
            key="payrolls",
            title="Nonfarm Payrolls: Monthly Change",
            kind="bar",
            load=_payrolls,
            freq="M",
            unit="thousands",
            sources=(s.PAYEMS,),
            clip_outliers=True,
            options=dict(y_title="Thousands of jobs"),
        ),
        Chart(
            key="survey_comparison",
            title="Establishment vs. Household Survey Employment",
            kind="line",
            load=_plain(loader.load_survey_comparison),
            freq="M",
            unit="thousands",
            description="Monthly change in employment, establishment (payrolls) survey vs. household survey.",
            sources=(s.PAYEMS, s.HOUSEHOLD_EMPLOYMENT),
            clip_outliers=True,
            options=dict(zero_line=True, y_title="Thousands of jobs"),
        ),
        Chart(
            key="ahe",
            title="Average Hourly Earnings",
            kind="line",
            load=_plain(loader.load_avg_hourly_earnings),
            freq="M",
            unit="pct",
            description="Year-over-year and monthly annualized growth rate.",
            sources=(s.AVG_HOURLY_EARNINGS,),
            options=dict(zero_line=True, y_title="% change"),
        ),
        Chart(
            key="claims",
            title="Initial Jobless Claims",
            kind="line",
            load=_plain(loader.load_jobless_claims),
            freq="W",
            unit="thousands",
            sources=(s.INITIAL_CLAIMS, s.INITIAL_CLAIMS_4WK_AVG),
            clip_outliers=True,
            options=dict(y_title="Claims (thousands)", derived={"4-Week Moving Average": "Initial Jobless Claims"}),
        ),
        Chart(
            key="labor_flows",
            title="JOLTS Labor Turnover Rates & Wage Growth",
            kind="line",
            load=_plain(loader.load_labor_flows),
            freq="M",
            unit="pct",
            description="Openings ÷ (employment + openings); hires, quits (voluntary, excluding retirements) "
            "and layoffs & discharges ÷ employment — all as published by BLS. Wage growth: average hourly "
            "earnings, all private employees, 6-month annualized.",
            sources=(
                s.JOLTS_OPENINGS_RATE,
                s.JOLTS_HIRES_RATE,
                s.JOLTS_QUITS_RATE,
                s.JOLTS_LAYOFFS_RATE,
                s.AVG_HOURLY_EARNINGS,
            ),
            clip_outliers=True,
            options=dict(y_title="%"),
        ),
        Chart(
            key="labor_tightness",
            title="Labor Market Tightness: Job Openings per Unemployed Worker",
            kind="line",
            load=_plain(loader.load_labor_tightness_ratio),
            freq="M",
            unit="ratio",
            description="JOLTS Job Openings ÷ Unemployed Persons. Above 1.2 signals a severe labor "
            "shortage; below 0.8 signals deteriorating labor demand.",
            sources=(s.JOLTS_OPENINGS, s.UNEMPLOYED_LEVEL),
            options=dict(
                y_title="Openings per unemployed worker",
                reference_lines=[
                    (loader.TIGHTNESS_SEVERE_SHORTAGE, "Severe Shortage (1.2)", STATUS["warning"]),
                    (loader.TIGHTNESS_DETERIORATION, "Deterioration (0.8)", STATUS["critical"]),
                ],
            ),
        ),
        Chart(
            key="lfpr",
            title="Labor Force Participation Rate by Age",
            kind="line",
            load=_plain(loader.load_lfpr_by_age),
            freq="M",
            unit="pct",
            sources=(s.LFPR_TOTAL, s.LFPR_16_19, s.LFPR_25_54, s.LFPR_55_PLUS),
            options=dict(y_title="%"),
        ),
    ],
)

CONSUMER = Section(
    slug="the-consumer",
    title="The Consumer",
    icon="🛍️",
    view_file="views/3_The_Consumer.py",
    load_kpis=loader.load_consumer_kpis,
    charts=[
        Chart(
            key="pce_income",
            title="Real PCE, Real Disposable Income & Savings Rate",
            kind="line",
            load=_plain(loader.load_pce_income_savings),
            freq="M",
            unit="pct",
            sources=(s.REAL_PCE, s.REAL_DPI, s.PERSONAL_SAVINGS_RATE),
            options=dict(zero_line=True, y_title="%"),
        ),
        Chart(
            key="retail_sales",
            title="Retail Sales",
            kind="line",
            load=_plain(loader.load_retail_sales),
            freq="M",
            unit="pct",
            description="Year-over-year % change.",
            sources=(s.RETAIL_SALES, s.RETAIL_SALES_EX_AUTOS, s.PCE_SERVICES_REAL),
            options=dict(zero_line=True, y_title="YoY % change"),
        ),
        Chart(
            key="dsr",
            title="Household Debt Service Ratio",
            kind="line",
            load=_plain(loader.load_household_dsr),
            freq="Q",
            unit="pct",
            sources=(s.HH_DSR_TOTAL, s.HH_DSR_MORTGAGE, s.HH_DSR_NON_MORTGAGE),
            options=dict(y_title="% of disposable income"),
        ),
        Chart(
            key="delinquencies",
            title="Consumer Debt Delinquency Rates",
            kind="line",
            load=_plain(loader.load_delinquencies),
            freq="Q",
            unit="pct",
            sources=(s.DELINQ_CONSUMER_BROAD, s.DELINQ_MORTGAGE, s.DELINQ_CREDIT_CARD),
            options=dict(y_title="% delinquent"),
        ),
    ],
)

CORPORATE = Section(
    slug="corporate-america",
    title="Corporate America",
    icon="🏢",
    view_file="views/4_Corporate_America.py",
    load_kpis=loader.load_corporate_kpis,
    charts=[
        Chart(
            key="corp_profits_yoy",
            title="Corporate Profits YoY%",
            kind="line",
            load=_plain(loader.load_corporate_profits_yoy),
            freq="Q",
            unit="pct",
            sources=(s.CORPORATE_PROFITS,),
            options=dict(zero_line=True, y_title="YoY % change"),
        ),
        Chart(
            key="corp_profits_gdp",
            title="Corporate Profits as a Share of GDP",
            kind="line",
            load=_plain(loader.load_corporate_profits_share_gdp),
            freq="Q",
            unit="pct",
            sources=(s.CORPORATE_PROFITS, s.GDP_NOMINAL),
            options=dict(y_title="% of GDP"),
        ),
        Chart(
            key="indpro",
            title="Industrial Production & Capacity Utilization",
            kind="dual",
            load=_plain(loader.load_industrial_production),
            freq="M",
            sources=(s.INDUSTRIAL_PRODUCTION, s.CAPACITY_UTILIZATION),
            options=dict(left_title="Industrial Production, YoY %", right_title="Capacity Utilization, %"),
        ),
        Chart(
            key="mfg_orders_inventories",
            title="Manufacturing Orders-to-Inventories Ratios",
            kind="dual",
            load=_plain(loader.load_manufacturing_ratios),
            freq="M",
            description="New orders ÷ inventories — a rising ratio signals demand outrunning stock "
            "(restocking); a falling ratio signals an inventory overhang.",
            sources=(
                s.DURABLE_GOODS_NEW_ORDERS,
                s.DURABLE_GOODS_INVENTORIES,
                s.TOTAL_MFG_NEW_ORDERS,
                s.TOTAL_MFG_INVENTORIES,
            ),
            options=dict(
                left_title="Durable Goods, Orders / Inventories",
                right_title="Total Manufacturing, Orders / Inventories",
            ),
        ),
        Chart(
            key="bond_spreads",
            title="Corporate Bond Spreads by Rating",
            kind="line",
            load=_plain(loader.load_bond_spreads),
            freq="D",
            unit="rate",
            description="Option-adjusted spread over Treasuries.",
            sources=(s.BOND_SPREAD_BBB, s.BOND_SPREAD_BB, s.BOND_SPREAD_B, s.BOND_SPREAD_CCC),
            options=dict(y_title="Spread (%)"),
        ),
        Chart(
            key="corp_credit_health",
            title="Corporate Delinquencies & Charge-Offs",
            kind="line",
            load=_plain(loader.load_corporate_delinquency_chargeoff),
            freq="Q",
            unit="pct",
            description="Business loans, commercial banks.",
            sources=(s.BUSINESS_LOAN_DELINQ, s.BUSINESS_LOAN_CHARGEOFF),
            options=dict(y_title="%"),
        ),
        Chart(
            key="bank_loan_allowance",
            title="Bank Loan Growth & Credit Loss Allowance Coverage",
            kind="dual",
            load=_plain(loader.load_bank_loan_allowance),
            freq="W",
            description="Allowance for credit losses held against total loans & leases, all commercial banks.",
            sources=(s.TOTAL_BANK_LOANS_LEASES, s.ALLOWANCE_CREDIT_LOSSES),
            full_width=True,
            options=dict(left_title="Total Loans & Leases, YoY %", right_title="Allowance, % of Total Loans"),
        ),
    ],
)

INVESTMENT = Section(
    slug="investment",
    title="Public & Private Investment",
    icon="🏗️",
    view_file="views/5_Public_and_Private_Investment.py",
    load_kpis=loader.load_investment_kpis,
    charts=[
        Chart(
            key="fixed_investment",
            title="Fixed Investment: Nonresidential vs. Residential",
            kind="line",
            load=_plain(loader.load_fixed_investment_yoy),
            freq="Q",
            unit="pct",
            description="Year-over-year % change.",
            sources=(s.NONRESIDENTIAL_FIXED_INVESTMENT_REAL, s.RESIDENTIAL_FIXED_INVESTMENT_REAL),
            options=dict(zero_line=True, y_title="YoY % change"),
        ),
        Chart(
            key="investment_contrib",
            title="Nonresidential Fixed Investment: Contribution by Component",
            kind="bar",
            load=_with_net_total(loader.load_investment_contributions, "Total Nonresidential Contribution"),
            freq="Q",
            unit="pp",
            description="Contribution to the quarterly annualized % change in real private fixed "
            "investment, percentage points. The dotted line is their sum — the total nonresidential "
            "contribution.",
            sources=(s.INVESTMENT_CONTRIB_STRUCTURES, s.INVESTMENT_CONTRIB_EQUIPMENT, s.INVESTMENT_CONTRIB_IP_PRODUCTS),
            options=dict(y_title="Percentage points"),
        ),
        Chart(
            key="housing",
            title="Housing Starts & Building Permits",
            kind="line",
            load=_plain(loader.load_housing),
            freq="M",
            unit="thousands",
            description="Seasonally adjusted annual rate.",
            sources=(s.HOUSING_STARTS, s.HOUSING_PERMITS),
            options=dict(y_title="Thousands of units (SAAR)"),
        ),
        Chart(
            key="inventory_ratio",
            title="Business Inventories & Inventory-to-Sales Ratio",
            kind="dual",
            load=_plain(loader.load_inventory_ratio),
            freq="M",
            sources=(s.BUSINESS_INVENTORIES, s.INVENTORY_SALES_RATIO),
            options=dict(left_title="Total Business Inventories, YoY %", right_title="Inventory-to-Sales Ratio"),
        ),
    ],
)

GOVERNMENT = Section(
    slug="government",
    title="Government",
    icon="🏛️",
    view_file="views/6_Government.py",
    load_kpis=loader.load_government_kpis,
    charts=[
        Chart(
            key="gov_consumption",
            title="Government Consumption & Investment YoY%",
            kind="line",
            load=_plain(loader.load_gov_consumption_yoy),
            freq="Q",
            unit="pct",
            sources=(s.GOV_CONSUMPTION_INVESTMENT_REAL,),
            options=dict(zero_line=True, y_title="YoY % change"),
        ),
        Chart(
            key="fiscal_balance",
            title="Federal Outlays vs. Receipts (% of GDP)",
            kind="gap",
            load=_plain(loader.load_fiscal_balance),
            freq="M",
            unit="pct",
            description="12-month totals as a share of GDP. The shaded gap is the deficit (or surplus).",
            sources=(s.MTS_OUTLAYS, s.MTS_RECEIPTS, s.GDP_NOMINAL),
            options=dict(y_title="% of GDP"),
        ),
        Chart(
            key="deficit_decomposition",
            title="Federal Deficit: Primary Deficit vs. Net Interest (% of GDP)",
            kind="bar",
            load=_deficit_decomposition,
            freq="M",
            unit="pct",
            description="12-month totals. Net interest is what the Treasury pays on the debt; the primary "
            "deficit is everything else (non-interest spending minus receipts). Treasury's monthly net "
            "interest data starts in 2015.",
            sources=(s.MTS_OUTLAYS, s.MTS_RECEIPTS, MTS_TABLE_9, s.GDP_NOMINAL),
            options=dict(y_title="% of GDP"),
        ),
        Chart(
            key="outlay_composition",
            title="Federal Spending by Category (% of GDP)",
            kind="area",
            load=_plain(loader.load_outlay_composition),
            freq="FY",
            unit="pct",
            description="By fiscal year (Oct–Sep), actual spending only. Mandatory covers programs such as "
            "Social Security, Medicare and Medicaid that run without annual appropriations; discretionary "
            "is set each year by Congress.",
            sources=(OMB_TABLE_8_4,),
            ranges=ANNUAL_RANGES,
            default_range=ANNUAL_DEFAULT_RANGE,
            options=dict(y_title="% of GDP", stacked=True, zero_line=False),
        ),
        Chart(
            key="fiscal_impulse",
            title="Fiscal Impulse vs. Growth and Unemployment",
            kind="line",
            load=_plain(loader.load_fiscal_impulse),
            freq="M",
            unit="pct",
            description="Fiscal impulse is the change in the 12-month deficit (% of GDP) from a year earlier: "
            "above zero, the deficit widened (stimulus). It includes automatic stabilizers, such as tax "
            "receipts falling in a recession, not only policy changes.",
            sources=(s.MTS_OUTLAYS, s.MTS_RECEIPTS, s.GDP_NOMINAL, s.REAL_GDP, s.UNRATE),
            clip_outliers=True,
            options=dict(zero_line=True, y_title="% / pp"),
        ),
        Chart(
            key="fed_debt_metrics",
            title="Publicly Held Federal Debt: % of GDP vs. % of US Wealth",
            kind="dual",
            load=_plain(loader.load_federal_debt_metrics),
            freq="Q",
            description="Debt held by the public (excludes intragovernmental holdings) relative to two "
            "different denominators.",
            sources=(s.FEDERAL_DEBT_PUBLIC_PCT_GDP, s.FEDERAL_DEBT_PUBLIC_LEVEL, s.HOUSEHOLD_NET_WORTH),
            options=dict(left_title="Debt, % of GDP", right_title="Debt, % of US Household Net Worth"),
        ),
        Chart(
            key="budget_flows",
            title="Where the Money Came From and Went (Latest Fiscal Year)",
            kind="sankey",
            load=_plain(loader.load_budget_flows),
            freq="FY",
            description="Federal receipts by source, plus borrowing to cover the deficit, flowing into "
            "spending by budget function. Shares are of total spending. Health includes Medicaid.",
            sources=(MTS_TABLE_9,),
            full_width=True,
            ranges=(),
        ),
    ],
)

PRICES = Section(
    slug="prices-monetary-policy",
    title="Prices & Monetary Policy",
    icon="💵",
    view_file="views/7_Prices_and_Monetary_Policy.py",
    load_kpis=loader.load_prices_kpis,
    charts=[
        Chart(
            key="cpi",
            title="CPI Inflation",
            kind="line",
            load=_plain(loader.load_cpi),
            freq="M",
            unit="pct",
            description="Year-over-year % change.",
            sources=(s.CPI, s.CORE_CPI, s.TRIMMED_MEAN_CPI),
            options=dict(zero_line=True, y_title="YoY % change"),
        ),
        Chart(
            key="pce_deflator",
            title="PCE Deflator Inflation",
            kind="line",
            load=_plain(loader.load_pce_deflator),
            freq="M",
            unit="pct",
            description="Year-over-year % change.",
            sources=(s.PCE_DEFLATOR, s.CORE_PCE_DEFLATOR, s.TRIMMED_MEAN_PCE),
            options=dict(zero_line=True, y_title="YoY % change"),
        ),
        Chart(
            key="breakeven_inflation",
            title="Breakeven Inflation Rates",
            kind="line",
            load=_plain(loader.load_breakeven_inflation),
            freq="D",
            unit="rate",
            description="Market-implied inflation expectations, derived from Treasury vs. TIPS yields.",
            sources=(s.BREAKEVEN_5Y, s.BREAKEVEN_10Y),
            options=dict(y_title="%"),
        ),
        Chart(
            key="rates",
            title="Interest Rates",
            kind="line",
            load=_plain(loader.load_interest_rates),
            freq="W",
            unit="rate",
            sources=(s.FED_FUNDS_RATE_DAILY, s.TREASURY_10Y, s.TREASURY_10Y_2Y_SPREAD),
            options=dict(zero_line="auto", y_title="%"),
        ),
        Chart(
            key="monetary_impulse",
            title="Monetary Impulse vs. Core PCE Inflation",
            kind="line",
            load=_plain(loader.load_monetary_impulse),
            freq="Q",
            unit="pct",
            description="Impulse: 200 × ln[(M2 × Velocity) ÷ (M2 × Velocity) two quarters earlier], "
            "using quarterly-average M2. Core PCE: 6-month change to each quarter-end month, "
            "annualized the same way. Quarterly, shown only where both are published.",
            sources=(s.M2_MONEY_SUPPLY, s.M2_VELOCITY, s.CORE_PCE_DEFLATOR),
            clip_outliers=True,
            options=dict(
                zero_line="auto",
                y_title="Annualized %",
                reference_lines=[
                    (loader.IMPULSE_INFLATIONARY_BREAKOUT, "Inflationary Breakout (7.5%)", STATUS["critical"]),
                    (loader.IMPULSE_DEFLATIONARY_COOLING, "Deflationary Cooling (1.5%)", STATUS["warning"]),
                ],
            ),
        ),
        Chart(
            key="fed_balance_sheet",
            title="Federal Reserve Total Assets",
            kind="line",
            load=_plain(loader.load_fed_balance_sheet),
            freq="W",
            unit="usd_b",
            sources=(s.FED_TOTAL_ASSETS,),
            options=dict(y_title="$ Billions"),
        ),
    ],
)

SECTIONS = [OVERVIEW, LABOR, CONSUMER, CORPORATE, INVESTMENT, GOVERNMENT, PRICES]
