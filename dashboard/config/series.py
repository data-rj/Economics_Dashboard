"""FRED series IDs and non-FRED source config, grouped by dashboard section.

IDs below were verified against fred.stlouisfed.org. There is
no clean native FRED bucket for LFPR 65+ or a combined 16-24 group, so the
age-participation chart uses the buckets FRED actually publishes (16-19,
25-54, 55+) rather than the originally-requested cut points.
"""

# ---- Shared (used across multiple pages) ----
# NBER-based recession indicator, monthly 0/1 dummy (trough method: shaded
# from the month after the peak through the trough month, peak month
# excluded) — used to shade recession periods behind every chart.
RECESSION_INDICATOR = "USREC"

# ---- GDP / Economic Overview ----
REAL_GDP = "GDPC1"  # Real GDP, quarterly, SAAR, chained $ -> used for YoY%
GDP_QOQ_ANNUALIZED = "A191RL1Q225SBEA"  # Real GDP, % change from preceding period, annual rate
GDP_NOMINAL = "GDP"  # Nominal GDP, quarterly SAAR
GDPNOW = "GDPNOW"  # Atlanta Fed GDPNow (published on FRED)
GDP_POTENTIAL = "GDPPOT"  # CBO Real Potential GDP, quarterly

NY_FED_NOWCAST_URL = (
    "https://www.newyorkfed.org/medialibrary/Research/Interactives/Data/NowCast/"
    "Downloads/New-York-Fed-Staff-Nowcast_download_data.xlsx"
)

# Contributions to % change in real GDP (BEA NIPA table 1.1.2)
GDP_CONTRIB_PCE = "DPCERY2Q224SBEA"
GDP_CONTRIB_INVESTMENT = "A006RY2Q224SBEA"
GDP_CONTRIB_NET_EXPORTS = "A019RY2Q224SBEA"
GDP_CONTRIB_GOVERNMENT = "A822RY2Q224SBEA"

# ---- Labor Market ----
UNRATE = "UNRATE"
U6RATE = "U6RATE"
PAYEMS = "PAYEMS"  # Total nonfarm payrolls, level, thousands
AVG_HOURLY_EARNINGS = "CES0500000003"
INITIAL_CLAIMS = "ICSA"
INITIAL_CLAIMS_4WK_AVG = "IC4WSA"
JOLTS_OPENINGS = "JTSJOL"

# JOLTS rates as BLS publishes them (total nonfarm, SA, rounded to 0.1):
# openings / (employment + openings); hires, quits and layoffs & discharges
# each / employment. Quits exclude retirements and transfers.
JOLTS_OPENINGS_RATE = "JTSJOR"
JOLTS_HIRES_RATE = "JTSHIR"
JOLTS_QUITS_RATE = "JTSQUR"
JOLTS_LAYOFFS_RATE = "JTSLDR"

UNEMPLOYED_LEVEL = "UNEMPLOY"  # Unemployment Level, thousands of persons
HOUSEHOLD_EMPLOYMENT = "CE16OV"  # Employment Level (household/CPS survey)

LFPR_TOTAL = "CIVPART"
LFPR_16_19 = "LNS11300012"
LFPR_25_54 = "LNS11300060"
LFPR_55_PLUS = "LNS11324230"

# ---- The Consumer ----
REAL_PCE = "PCEC96"
REAL_DPI = "DSPIC96"
PERSONAL_SAVINGS_RATE = "PSAVERT"
RETAIL_SALES = "RSAFS"
RETAIL_SALES_EX_AUTOS = "RSFSXMV"
PCE_SERVICES_REAL = "PCESC96"

HH_DSR_TOTAL = "TDSP"
HH_DSR_MORTGAGE = "MDSP"
HH_DSR_NON_MORTGAGE = "CDSP"  # native "consumer" (non-mortgage) DSR series

DELINQ_CONSUMER_BROAD = "DRCLACBS"
DELINQ_MORTGAGE = "DRSFRMACBS"
DELINQ_CREDIT_CARD = "DRCCLACBS"

# ---- Corporate America ----
CORPORATE_PROFITS = "CPATAX"  # after-tax w/ IVA & CCAdj — the "headline" profits figure
INDUSTRIAL_PRODUCTION = "INDPRO"
CAPACITY_UTILIZATION = "TCU"

BOND_SPREAD_BBB = "BAMLC0A4CBBB"
BOND_SPREAD_BB = "BAMLH0A1HYBB"
BOND_SPREAD_B = "BAMLH0A2HYB"
BOND_SPREAD_CCC = "BAMLH0A3HYC"
HIGH_YIELD_COMPOSITE_OAS = "BAMLH0A0HYM2"  # ICE BofA US High Yield Index OAS (broad composite)

BUSINESS_LOAN_DELINQ = "DRBLACBS"
BUSINESS_LOAN_CHARGEOFF = "CORBLACBS"

# Fed H.8 weekly series. ALLACBW027SBOG is the "LESS: Allowance for Credit
# Losses on Loans and Leases" reserve banks hold against TOTLL — i.e. a loan
# loss reserve coverage ratio when expressed as a % of TOTLL, not a separate
# loan balance despite the ticker's resemblance to a loan series.
TOTAL_BANK_LOANS_LEASES = "TOTLL"
ALLOWANCE_CREDIT_LOSSES = "ALLACBW027SBOG"

# Orders-to-inventories ratios (Census M3 survey) — verified against FRED
# before use; note AMTMNO (NOT "NEWORDER", which is the narrower Nondefense
# Capital Goods Excl. Aircraft series — scope-mismatched against the total
# manufacturing inventories denominator below).
DURABLE_GOODS_NEW_ORDERS = "DGORDER"
DURABLE_GOODS_INVENTORIES = "AMDMTI"
TOTAL_MFG_NEW_ORDERS = "AMTMNO"
TOTAL_MFG_INVENTORIES = "MNFCTRIMSA"

# ---- Investment ----
NONRESIDENTIAL_FIXED_INVESTMENT_REAL = "PNFIC1"
RESIDENTIAL_FIXED_INVESTMENT_REAL = "PRFIC1"

# Contribution of each nonresidential component to the % change in real
# PRIVATE FIXED INVESTMENT (BEA table 5.3.2, "RZ2" suffix) — not to overall
# GDP growth (that would be the "RY2" siblings A009/Y033/Y001RY2Q224SBEA).
INVESTMENT_CONTRIB_STRUCTURES = "B009RZ2Q224SBEA"
INVESTMENT_CONTRIB_EQUIPMENT = "Y033RZ2Q224SBEA"
INVESTMENT_CONTRIB_IP_PRODUCTS = "Y001RZ2Q224SBEA"

HOUSING_STARTS = "HOUST"
HOUSING_PERMITS = "PERMIT"

BUSINESS_INVENTORIES = "BUSINV"
INVENTORY_SALES_RATIO = "ISRATIO"

# ---- Government ----
GOV_CONSUMPTION_INVESTMENT_REAL = "GCEC1"

# Monthly Treasury Statement on FRED: budget-basis totals, millions of
# dollars, not seasonally adjusted, from Oct 1980. Used as 12-month sums.
MTS_RECEIPTS = "MTSR133FMS"
MTS_OUTLAYS = "MTSO133FMS"

# Not on FRED, fetched directly:
# - Treasury Fiscal Data, Monthly Treasury Statement Table 9 (receipts by
#   source, outlays by function, from Mar 2015; amounts in dollars). Supplies
#   monthly net interest and the fiscal-year budget flows.
TREASURY_MTS_TABLE9_URL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/mts/mts_table_9"
# - OMB Historical Tables, Table 8.4 (outlays by Budget Enforcement Act
#   category as % of GDP, fiscal years from 1962). Its file name changes with
#   each budget (e.g. hist08z4_fy2027.xlsx), so it's found from this page.
OMB_HISTORICAL_TABLES_URL = "https://www.whitehouse.gov/omb/information-resources/budget/historical-tables/"

# Debt held by the public excludes intragovernmental holdings (e.g. the
# Social Security trust fund) — the Treasury/OMB measure of debt actually
# owed to outside creditors, as opposed to GFDEGDQ188S (gross/total debt).
FEDERAL_DEBT_PUBLIC_PCT_GDP = "FYGFGDQ188S"
FEDERAL_DEBT_PUBLIC_LEVEL = "FYGFDPUN"  # millions of dollars
HOUSEHOLD_NET_WORTH = "TNWBSHNO"  # Fed Z.1, millions of dollars — "US wealth"

# ---- Prices & Monetary Policy ----
CPI = "CPIAUCSL"
CORE_CPI = "CPILFESL"
TRIMMED_MEAN_CPI = "TRMMEANCPIM159SFRBCLE"

PCE_DEFLATOR = "PCEPI"
CORE_PCE_DEFLATOR = "PCEPILFE"
TRIMMED_MEAN_PCE = "PCETRIM12M159SFRBDAL"

BREAKEVEN_5Y = "T5YIE"  # 5-Year Breakeven Inflation Rate
BREAKEVEN_10Y = "T10YIE"  # 10-Year Breakeven Inflation Rate

FED_FUNDS_RATE_DAILY = "DFF"
TREASURY_10Y = "DGS10"
TREASURY_10Y_2Y_SPREAD = "T10Y2Y"

M2_MONEY_SUPPLY = "M2SL"
M2_VELOCITY = "M2V"
FED_TOTAL_ASSETS = "WALCL"
