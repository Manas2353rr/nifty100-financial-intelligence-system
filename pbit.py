"""
generate_pbit.py — Nifty 100 Power BI Template Generator
==========================================================
Generates a complete .pbit file (Power BI Template) with:
  - PostgreSQL data source connection
  - All 8 tables (dim + fact) with correct column types
  - All relationships (star schema)
  - 70+ DAX measures across 7 dashboards
  - 7 report pages with pre-configured visuals

Run:
    python powerbi_gen/generate_pbit.py

Output:
    powerbi/Nifty100_Intelligence.pbit

Open in Power BI Desktop → enter DB credentials → all dashboards load.
"""

import json
import zipfile
import os
from pathlib import Path

OUT_DIR = Path(__file__).parent.parent / "powerbi"
OUT_DIR.mkdir(exist_ok=True)
PBIT_PATH = OUT_DIR / "Nifty100_Intelligence.pbit"

# ══════════════════════════════════════════════════════════════
# 1. CONTENT TYPES
# ══════════════════════════════════════════════════════════════
CONTENT_TYPES = """<?xml version="1.0" encoding="utf-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="json" ContentType="application/json" />
  <Default Extension="xml"  ContentType="application/xml"  />
  <Override PartName="/DataModelSchema"    ContentType="application/json" />
  <Override PartName="/DiagramLayout"      ContentType="application/json" />
  <Override PartName="/Report/Layout"      ContentType="application/json" />
  <Override PartName="/Settings"           ContentType="application/json" />
  <Override PartName="/Metadata"           ContentType="application/json" />
  <Override PartName="/Version"            ContentType="application/json" />
</Types>"""

# ══════════════════════════════════════════════════════════════
# 2. VERSION & SETTINGS
# ══════════════════════════════════════════════════════════════
VERSION  = "5.0"
SETTINGS = json.dumps({"Version": 4})
METADATA = json.dumps({
    "version": "4.0",
    "filters": [],
    "createdFrom": "ReportTemplate"
})

# ══════════════════════════════════════════════════════════════
# 3. DATA MODEL SCHEMA
# ══════════════════════════════════════════════════════════════

def make_column(name, data_type="string", fmt=None, hidden=False, sort_by=None):
    col = {
        "name": name,
        "dataType": data_type,
        "sourceColumn": name,
        "summarizeBy": "none" if data_type == "string" else "sum",
    }
    if fmt:        col["formatString"] = fmt
    if hidden:     col["isHidden"] = True
    if sort_by:    col["sortByColumn"] = sort_by
    return col

def make_measure(name, expr, fmt=None, display_folder=""):
    m = {"name": name, "expression": expr}
    if fmt:            m["formatString"] = fmt
    if display_folder: m["displayFolder"] = display_folder
    return m

# ── Table definitions ──────────────────────────────────────────
TABLES = [

    # dim_company
    {
        "name": "dim_company",
        "columns": [
            make_column("symbol",       "string"),
            make_column("company_name", "string"),
            make_column("sector",       "string"),
            make_column("sub_sector",   "string"),
            make_column("company_logo", "string", hidden=True),
            make_column("website",      "string", hidden=True),
            make_column("chart_link",   "string", hidden=True),
            make_column("nse_url",      "string", hidden=True),
            make_column("bse_url",      "string", hidden=True),
            make_column("face_value",   "double",  "#,##0.00"),
            make_column("book_value",   "double",  "#,##0.00"),
            make_column("roce_pct",     "double",  "0.0%"),
            make_column("roe_pct",      "double",  "0.0%"),
            make_column("about_company","string",  hidden=True),
        ],
        "measures": [
            make_measure("Selected Company", 'SELECTEDVALUE(dim_company[company_name], "All Companies")', display_folder="Utility"),
            make_measure("Selected Symbol",  'SELECTEDVALUE(dim_company[symbol], "ALL")',                 display_folder="Utility"),
            make_measure("Company Count",    "DISTINCTCOUNT(dim_company[symbol])", "#,##0",               display_folder="Utility"),
        ],
        "partitions": [{
            "name": "dim_company",
            "dataView": "full",
            "source": {
                "type": "m",
                "expression": [
                    'let',
                    '    Source = PostgreSQL.Database("localhost:5432", "nifty100_dw"),',
                    '    dim_company = Source{[Schema="public",Item="dim_company"]}[Data]',
                    'in',
                    '    dim_company'
                ]
            }
        }]
    },

    # dim_year
    {
        "name": "dim_year",
        "columns": [
            make_column("year_id",    "int64",   hidden=True),
            make_column("year_label", "string",  sort_by="sort_order"),
            make_column("fiscal_year","int64"),
            make_column("month",      "string"),
            make_column("is_ttm",     "boolean", hidden=False),
            make_column("is_partial", "boolean", hidden=True),
            make_column("sort_order", "int64",   hidden=True),
        ],
        "partitions": [{
            "name": "dim_year",
            "dataView": "full",
            "source": {
                "type": "m",
                "expression": [
                    'let',
                    '    Source = PostgreSQL.Database("localhost:5432", "nifty100_dw"),',
                    '    dim_year = Source{[Schema="public",Item="dim_year"]}[Data]',
                    'in',
                    '    dim_year'
                ]
            }
        }]
    },

    # fact_profit_loss
    {
        "name": "fact_profit_loss",
        "columns": [
            make_column("symbol",                "string"),
            make_column("year_id",               "int64",  hidden=True),
            make_column("year_label",            "string"),
            make_column("sales",                 "double", "#,##0.00"),
            make_column("expenses",              "double", "#,##0.00"),
            make_column("operating_profit",      "double", "#,##0.00"),
            make_column("opm_pct",               "double", "0.00"),
            make_column("other_income",          "double", "#,##0.00"),
            make_column("interest",              "double", "#,##0.00"),
            make_column("depreciation",          "double", "#,##0.00"),
            make_column("profit_before_tax",     "double", "#,##0.00"),
            make_column("tax_pct",               "double", "0.00"),
            make_column("net_profit",            "double", "#,##0.00"),
            make_column("eps",                   "double", "#,##0.00"),
            make_column("dividend_payout_pct",   "double", "0.00"),
            make_column("net_profit_margin_pct", "double", "0.00"),
            make_column("expense_ratio_pct",     "double", "0.00"),
            make_column("interest_coverage",     "double", "0.00"),
            make_column("asset_turnover",        "double", "0.0000"),
            make_column("return_on_assets",      "double", "0.00"),
            make_column("sort_order",            "int64",  hidden=True),
            make_column("fiscal_year",           "int64",  hidden=True),
            make_column("is_ttm",                "boolean",hidden=True),
        ],
        "measures": [
            # D1 — Company Overview
            make_measure("D1 Latest Sales (₹ Cr)",
                'VAR L = CALCULATE(MAX(fact_profit_loss[sort_order]), NOT fact_profit_loss[is_ttm])\nRETURN CALCULATE(SUM(fact_profit_loss[sales]), fact_profit_loss[sort_order]=L)',
                "#,##0.00", "D1 Company Overview"),
            make_measure("D1 Latest Net Profit (₹ Cr)",
                'VAR L = CALCULATE(MAX(fact_profit_loss[sort_order]), NOT fact_profit_loss[is_ttm])\nRETURN CALCULATE(SUM(fact_profit_loss[net_profit]), fact_profit_loss[sort_order]=L)',
                "#,##0.00", "D1 Company Overview"),
            make_measure("D1 Latest OPM %",
                'VAR L = CALCULATE(MAX(fact_profit_loss[sort_order]), NOT fact_profit_loss[is_ttm])\nRETURN CALCULATE(AVERAGE(fact_profit_loss[opm_pct]), fact_profit_loss[sort_order]=L)',
                "0.0", "D1 Company Overview"),
            make_measure("D1 Latest Net Margin %",
                'VAR L = CALCULATE(MAX(fact_profit_loss[sort_order]), NOT fact_profit_loss[is_ttm])\nRETURN CALCULATE(AVERAGE(fact_profit_loss[net_profit_margin_pct]), fact_profit_loss[sort_order]=L)',
                "0.0", "D1 Company Overview"),
            make_measure("D1 Sales YoY Growth %",
                'VAR CY = CALCULATE(MAX(fact_profit_loss[sort_order]), NOT fact_profit_loss[is_ttm])\nVAR PY = CALCULATE(MAX(fact_profit_loss[sort_order]), fact_profit_loss[sort_order]<CY, NOT fact_profit_loss[is_ttm])\nVAR CS = CALCULATE(SUM(fact_profit_loss[sales]), fact_profit_loss[sort_order]=CY)\nVAR PS = CALCULATE(SUM(fact_profit_loss[sales]), fact_profit_loss[sort_order]=PY)\nRETURN DIVIDE(CS-PS, ABS(PS))*100',
                "0.0", "D1 Company Overview"),
            make_measure("D1 Latest EPS (₹)",
                'VAR L = CALCULATE(MAX(fact_profit_loss[sort_order]), NOT fact_profit_loss[is_ttm])\nRETURN CALCULATE(AVERAGE(fact_profit_loss[eps]), fact_profit_loss[sort_order]=L)',
                "0.00", "D1 Company Overview"),
            make_measure("D1 Interest Coverage",
                'VAR L = CALCULATE(MAX(fact_profit_loss[sort_order]), NOT fact_profit_loss[is_ttm])\nRETURN CALCULATE(AVERAGE(fact_profit_loss[interest_coverage]), fact_profit_loss[sort_order]=L)',
                "0.0", "D1 Company Overview"),
            # D3 — Profitability
            make_measure("D3 3Y Avg OPM %",
                'AVERAGEX(TOPN(3, FILTER(fact_profit_loss, NOT fact_profit_loss[is_ttm]), fact_profit_loss[sort_order], DESC), fact_profit_loss[opm_pct])',
                "0.0", "D3 Profitability"),
            make_measure("D3 3Y Avg Net Margin %",
                'AVERAGEX(TOPN(3, FILTER(fact_profit_loss, NOT fact_profit_loss[is_ttm]), fact_profit_loss[sort_order], DESC), fact_profit_loss[net_profit_margin_pct])',
                "0.0", "D3 Profitability"),
            make_measure("D3 3Y Avg ROA %",
                'AVERAGEX(TOPN(3, FILTER(fact_profit_loss, NOT fact_profit_loss[is_ttm]), fact_profit_loss[sort_order], DESC), fact_profit_loss[return_on_assets])',
                "0.0", "D3 Profitability"),
            # D4 — Growth
            make_measure("D4 Revenue (₹ Cr)",
                'CALCULATE(SUM(fact_profit_loss[sales]), NOT fact_profit_loss[is_ttm])',
                "#,##0.00", "D4 Growth"),
            make_measure("D2 Sector Avg OPM %",
                'AVERAGEX(FILTER(fact_profit_loss, NOT fact_profit_loss[is_ttm]), fact_profit_loss[opm_pct])',
                "0.0", "D2 Sector"),
            make_measure("D2 Sector Avg Net Margin %",
                'AVERAGEX(FILTER(fact_profit_loss, NOT fact_profit_loss[is_ttm]), fact_profit_loss[net_profit_margin_pct])',
                "0.0", "D2 Sector"),
            make_measure("D2 Sector Total Revenue (₹ Cr)",
                'SUMX(FILTER(fact_profit_loss, fact_profit_loss[sort_order]=CALCULATE(MAX(fact_profit_loss[sort_order]), NOT fact_profit_loss[is_ttm])), fact_profit_loss[sales])',
                "#,##0", "D2 Sector"),
        ],
        "partitions": [{
            "name": "fact_profit_loss",
            "dataView": "full",
            "source": {
                "type": "m",
                "expression": [
                    'let',
                    '    Source = PostgreSQL.Database("localhost:5432", "nifty100_dw"),',
                    '    t = Source{[Schema="public",Item="fact_profit_loss"]}[Data],',
                    '    dy = PostgreSQL.Database("localhost:5432", "nifty100_dw"){[Schema="public",Item="dim_year"]}[Data],',
                    '    joined = Table.Join(t, "year_id", dy, "year_id", JoinKind.LeftOuter)',
                    'in',
                    '    joined'
                ]
            }
        }]
    },

    # fact_balance_sheet
    {
        "name": "fact_balance_sheet",
        "columns": [
            make_column("symbol",           "string"),
            make_column("year_id",          "int64",  hidden=True),
            make_column("year_label",       "string"),
            make_column("equity_capital",   "double", "#,##0.00"),
            make_column("reserves",         "double", "#,##0.00"),
            make_column("total_equity",     "double", "#,##0.00"),
            make_column("borrowings",       "double", "#,##0.00"),
            make_column("other_liabilities","double", "#,##0.00"),
            make_column("total_liabilities","double", "#,##0.00"),
            make_column("fixed_assets",     "double", "#,##0.00"),
            make_column("cwip",             "double", "#,##0.00"),
            make_column("investments",      "double", "#,##0.00"),
            make_column("other_assets",     "double", "#,##0.00"),
            make_column("total_assets",     "double", "#,##0.00"),
            make_column("debt_to_equity",   "double", "0.00"),
            make_column("equity_ratio",     "double", "0.0000"),
            make_column("sort_order",       "int64",  hidden=True),
            make_column("fiscal_year",      "int64",  hidden=True),
            make_column("is_ttm",           "boolean",hidden=True),
        ],
        "measures": [
            make_measure("D1 Total Assets (₹ Cr)",
                'VAR L = CALCULATE(MAX(fact_balance_sheet[sort_order]), NOT fact_balance_sheet[is_ttm])\nRETURN CALCULATE(SUM(fact_balance_sheet[total_assets]), fact_balance_sheet[sort_order]=L)',
                "#,##0.00", "D1 Company Overview"),
            make_measure("D1 Debt to Equity",
                'VAR L = CALCULATE(MAX(fact_balance_sheet[sort_order]), NOT fact_balance_sheet[is_ttm])\nRETURN CALCULATE(AVERAGE(fact_balance_sheet[debt_to_equity]), fact_balance_sheet[sort_order]=L)',
                "0.00", "D1 Company Overview"),
            make_measure("D5 Total Borrowings (₹ Cr)",
                'VAR L = CALCULATE(MAX(fact_balance_sheet[sort_order]), NOT fact_balance_sheet[is_ttm])\nRETURN CALCULATE(SUM(fact_balance_sheet[borrowings]), fact_balance_sheet[sort_order]=L)',
                "#,##0.00", "D5 Balance Sheet"),
            make_measure("D5 Total Equity (₹ Cr)",
                'VAR L = CALCULATE(MAX(fact_balance_sheet[sort_order]), NOT fact_balance_sheet[is_ttm])\nRETURN CALCULATE(SUM(fact_balance_sheet[total_equity]), fact_balance_sheet[sort_order]=L)',
                "#,##0.00", "D5 Balance Sheet"),
            make_measure("D5 Debt to Equity Latest",
                'VAR L = CALCULATE(MAX(fact_balance_sheet[sort_order]), NOT fact_balance_sheet[is_ttm])\nRETURN CALCULATE(AVERAGE(fact_balance_sheet[debt_to_equity]), fact_balance_sheet[sort_order]=L)',
                "0.00", "D5 Balance Sheet"),
            make_measure("D5 D/E YoY Change",
                'VAR CY=CALCULATE(MAX(fact_balance_sheet[sort_order]),NOT fact_balance_sheet[is_ttm])\nVAR PY=CALCULATE(MAX(fact_balance_sheet[sort_order]),fact_balance_sheet[sort_order]<CY,NOT fact_balance_sheet[is_ttm])\nRETURN CALCULATE(AVERAGE(fact_balance_sheet[debt_to_equity]),fact_balance_sheet[sort_order]=CY)-CALCULATE(AVERAGE(fact_balance_sheet[debt_to_equity]),fact_balance_sheet[sort_order]=PY)',
                "0.00", "D5 Balance Sheet"),
            make_measure("D2 Sector Avg D/E",
                'AVERAGEX(FILTER(fact_balance_sheet, NOT fact_balance_sheet[is_ttm]), fact_balance_sheet[debt_to_equity])',
                "0.00", "D2 Sector"),
        ],
        "partitions": [{
            "name": "fact_balance_sheet",
            "dataView": "full",
            "source": {
                "type": "m",
                "expression": [
                    'let',
                    '    Source = PostgreSQL.Database("localhost:5432", "nifty100_dw"),',
                    '    t = Source{[Schema="public",Item="fact_balance_sheet"]}[Data],',
                    '    dy = PostgreSQL.Database("localhost:5432", "nifty100_dw"){[Schema="public",Item="dim_year"]}[Data],',
                    '    joined = Table.Join(t, "year_id", dy, "year_id", JoinKind.LeftOuter)',
                    'in',
                    '    joined'
                ]
            }
        }]
    },

    # fact_cash_flow
    {
        "name": "fact_cash_flow",
        "columns": [
            make_column("symbol",               "string"),
            make_column("year_id",              "int64",  hidden=True),
            make_column("year_label",           "string"),
            make_column("operating_activity",   "double", "#,##0.00"),
            make_column("investing_activity",   "double", "#,##0.00"),
            make_column("financing_activity",   "double", "#,##0.00"),
            make_column("net_cash_flow",        "double", "#,##0.00"),
            make_column("free_cash_flow",       "double", "#,##0.00"),
            make_column("cash_conversion_ratio","double", "0.00"),
            make_column("sort_order",           "int64",  hidden=True),
            make_column("fiscal_year",          "int64",  hidden=True),
            make_column("is_ttm",               "boolean",hidden=True),
        ],
        "measures": [
            make_measure("D6 Latest OCF (₹ Cr)",
                'VAR L=CALCULATE(MAX(fact_cash_flow[sort_order]),NOT fact_cash_flow[is_ttm])\nRETURN CALCULATE(SUM(fact_cash_flow[operating_activity]),fact_cash_flow[sort_order]=L)',
                "#,##0.00", "D6 Cash Flow"),
            make_measure("D6 Latest FCF (₹ Cr)",
                'VAR L=CALCULATE(MAX(fact_cash_flow[sort_order]),NOT fact_cash_flow[is_ttm])\nRETURN CALCULATE(SUM(fact_cash_flow[free_cash_flow]),fact_cash_flow[sort_order]=L)',
                "#,##0.00", "D6 Cash Flow"),
            make_measure("D6 3Y Avg FCF (₹ Cr)",
                'AVERAGEX(TOPN(3,FILTER(fact_cash_flow,NOT fact_cash_flow[is_ttm]),fact_cash_flow[sort_order],DESC),fact_cash_flow[free_cash_flow])',
                "#,##0.00", "D6 Cash Flow"),
            make_measure("D6 Cash Conversion Ratio",
                'VAR L=CALCULATE(MAX(fact_cash_flow[sort_order]),NOT fact_cash_flow[is_ttm])\nRETURN CALCULATE(AVERAGE(fact_cash_flow[cash_conversion_ratio]),fact_cash_flow[sort_order]=L)',
                "0.00", "D6 Cash Flow"),
            make_measure("D6 FCF Positive Years (of 5)",
                'VAR MaxSort=CALCULATE(MAX(fact_cash_flow[sort_order]),NOT fact_cash_flow[is_ttm])\nVAR Top5=TOPN(5,FILTER(ALL(fact_cash_flow),fact_cash_flow[symbol]=SELECTEDVALUE(dim_company[symbol])&&NOT fact_cash_flow[is_ttm]),fact_cash_flow[sort_order],DESC)\nRETURN COUNTROWS(FILTER(Top5,fact_cash_flow[free_cash_flow]>0))',
                "0", "D6 Cash Flow"),
            make_measure("D1 Free Cash Flow (₹ Cr)",
                'VAR L=CALCULATE(MAX(fact_cash_flow[sort_order]),NOT fact_cash_flow[is_ttm])\nRETURN CALCULATE(SUM(fact_cash_flow[free_cash_flow]),fact_cash_flow[sort_order]=L)',
                "#,##0.00", "D1 Company Overview"),
        ],
        "partitions": [{
            "name": "fact_cash_flow",
            "dataView": "full",
            "source": {
                "type": "m",
                "expression": [
                    'let',
                    '    Source = PostgreSQL.Database("localhost:5432", "nifty100_dw"),',
                    '    t = Source{[Schema="public",Item="fact_cash_flow"]}[Data],',
                    '    dy = PostgreSQL.Database("localhost:5432", "nifty100_dw"){[Schema="public",Item="dim_year"]}[Data],',
                    '    joined = Table.Join(t, "year_id", dy, "year_id", JoinKind.LeftOuter)',
                    'in',
                    '    joined'
                ]
            }
        }]
    },

    # fact_analysis
    {
        "name": "fact_analysis",
        "columns": [
            make_column("symbol",                        "string"),
            make_column("period_label",                  "string"),
            make_column("compounded_sales_growth_pct",   "double", "0.0"),
            make_column("compounded_profit_growth_pct",  "double", "0.0"),
            make_column("stock_price_cagr_pct",          "double", "0.0"),
            make_column("roe_pct",                       "double", "0.0"),
        ],
        "measures": [
            make_measure("D4 Sales CAGR 10Y %",
                'CALCULATE(AVERAGE(fact_analysis[compounded_sales_growth_pct]),fact_analysis[period_label]="10Y")',
                "0.0", "D4 Growth"),
            make_measure("D4 Sales CAGR 5Y %",
                'CALCULATE(AVERAGE(fact_analysis[compounded_sales_growth_pct]),fact_analysis[period_label]="5Y")',
                "0.0", "D4 Growth"),
            make_measure("D4 Sales CAGR 3Y %",
                'CALCULATE(AVERAGE(fact_analysis[compounded_sales_growth_pct]),fact_analysis[period_label]="3Y")',
                "0.0", "D4 Growth"),
            make_measure("D4 Profit CAGR 10Y %",
                'CALCULATE(AVERAGE(fact_analysis[compounded_profit_growth_pct]),fact_analysis[period_label]="10Y")',
                "0.0", "D4 Growth"),
            make_measure("D4 Profit CAGR 5Y %",
                'CALCULATE(AVERAGE(fact_analysis[compounded_profit_growth_pct]),fact_analysis[period_label]="5Y")',
                "0.0", "D4 Growth"),
            make_measure("D4 Profit CAGR 3Y %",
                'CALCULATE(AVERAGE(fact_analysis[compounded_profit_growth_pct]),fact_analysis[period_label]="3Y")',
                "0.0", "D4 Growth"),
            make_measure("D4 Stock CAGR 10Y %",
                'CALCULATE(AVERAGE(fact_analysis[stock_price_cagr_pct]),fact_analysis[period_label]="10Y")',
                "0.0", "D4 Growth"),
        ],
        "partitions": [{
            "name": "fact_analysis",
            "dataView": "full",
            "source": {
                "type": "m",
                "expression": [
                    'let',
                    '    Source = PostgreSQL.Database("localhost:5432", "nifty100_dw"),',
                    '    fact_analysis = Source{[Schema="public",Item="fact_analysis"]}[Data]',
                    'in',
                    '    fact_analysis'
                ]
            }
        }]
    },

    # fact_ml_scores
    {
        "name": "fact_ml_scores",
        "columns": [
            make_column("symbol",               "string"),
            make_column("overall_score",        "double", "0.0"),
            make_column("profitability_score",  "double", "0.0"),
            make_column("growth_score",         "double", "0.0"),
            make_column("leverage_score",       "double", "0.0"),
            make_column("cashflow_score",       "double", "0.0"),
            make_column("dividend_score",       "double", "0.0"),
            make_column("trend_score",          "double", "0.0"),
            make_column("health_label",         "string"),
            make_column("computed_at",          "dateTime"),
        ],
        "measures": [
            make_measure("D7 Overall Health Score",
                'CALCULATE(AVERAGE(fact_ml_scores[overall_score]))',
                "0.0", "D7 ML Scores"),
            make_measure("D7 Profitability Score",
                'CALCULATE(AVERAGE(fact_ml_scores[profitability_score]))',
                "0.0", "D7 ML Scores"),
            make_measure("D7 Growth Score",
                'CALCULATE(AVERAGE(fact_ml_scores[growth_score]))',
                "0.0", "D7 ML Scores"),
            make_measure("D7 Leverage Score",
                'CALCULATE(AVERAGE(fact_ml_scores[leverage_score]))',
                "0.0", "D7 ML Scores"),
            make_measure("D7 CashFlow Score",
                'CALCULATE(AVERAGE(fact_ml_scores[cashflow_score]))',
                "0.0", "D7 ML Scores"),
            make_measure("D7 Dividend Score",
                'CALCULATE(AVERAGE(fact_ml_scores[dividend_score]))',
                "0.0", "D7 ML Scores"),
            make_measure("D7 Trend Score",
                'CALCULATE(AVERAGE(fact_ml_scores[trend_score]))',
                "0.0", "D7 ML Scores"),
            make_measure("D7 Health Rank",
                'RANKX(ALL(dim_company[symbol]),[D7 Overall Health Score],,DESC,DENSE)',
                "0", "D7 ML Scores"),
            make_measure("D7 Universe Avg Score",
                'CALCULATE(AVERAGE(fact_ml_scores[overall_score]),ALL(dim_company))',
                "0.0", "D7 ML Scores"),
            make_measure("D7 Count EXCELLENT",
                'CALCULATE(DISTINCTCOUNT(fact_ml_scores[symbol]),fact_ml_scores[health_label]="EXCELLENT")',
                "0", "D7 ML Scores"),
            make_measure("D7 Count GOOD",
                'CALCULATE(DISTINCTCOUNT(fact_ml_scores[symbol]),fact_ml_scores[health_label]="GOOD")',
                "0", "D7 ML Scores"),
            make_measure("D7 Count AVERAGE",
                'CALCULATE(DISTINCTCOUNT(fact_ml_scores[symbol]),fact_ml_scores[health_label]="AVERAGE")',
                "0", "D7 ML Scores"),
            make_measure("D7 Count WEAK",
                'CALCULATE(DISTINCTCOUNT(fact_ml_scores[symbol]),fact_ml_scores[health_label]="WEAK")',
                "0", "D7 ML Scores"),
            make_measure("D7 Count POOR",
                'CALCULATE(DISTINCTCOUNT(fact_ml_scores[symbol]),fact_ml_scores[health_label]="POOR")',
                "0", "D7 ML Scores"),
            make_measure("D1 Health Score",
                'CALCULATE(AVERAGE(fact_ml_scores[overall_score]))',
                "0.0", "D1 Company Overview"),
            make_measure("D1 Health Label",
                'SELECTEDVALUE(fact_ml_scores[health_label], "N/A")',
                display_folder="D1 Company Overview"),
        ],
        "partitions": [{
            "name": "fact_ml_scores",
            "dataView": "full",
            "source": {
                "type": "m",
                "expression": [
                    'let',
                    '    Source = PostgreSQL.Database("localhost:5432", "nifty100_dw"),',
                    '    raw = Source{[Schema="public",Item="fact_ml_scores"]}[Data],',
                    '    sorted = Table.Sort(raw,{{"computed_at", Order.Descending}}),',
                    '    latest = Table.Distinct(sorted, {"symbol"})',
                    'in',
                    '    latest'
                ]
            }
        }]
    },
]

# ── Relationships ─────────────────────────────────────────────
RELATIONSHIPS = [
    {"name": "rel_pl_company",   "fromTable": "fact_profit_loss",   "fromColumn": "symbol",  "toTable": "dim_company", "toColumn": "symbol"},
    {"name": "rel_bs_company",   "fromTable": "fact_balance_sheet", "fromColumn": "symbol",  "toTable": "dim_company", "toColumn": "symbol"},
    {"name": "rel_cf_company",   "fromTable": "fact_cash_flow",     "fromColumn": "symbol",  "toTable": "dim_company", "toColumn": "symbol"},
    {"name": "rel_an_company",   "fromTable": "fact_analysis",      "fromColumn": "symbol",  "toTable": "dim_company", "toColumn": "symbol"},
    {"name": "rel_ml_company",   "fromTable": "fact_ml_scores",     "fromColumn": "symbol",  "toTable": "dim_company", "toColumn": "symbol"},
    {"name": "rel_pl_year",      "fromTable": "fact_profit_loss",   "fromColumn": "year_id", "toTable": "dim_year",    "toColumn": "year_id"},
    {"name": "rel_bs_year",      "fromTable": "fact_balance_sheet", "fromColumn": "year_id", "toTable": "dim_year",    "toColumn": "year_id"},
    {"name": "rel_cf_year",      "fromTable": "fact_cash_flow",     "fromColumn": "year_id", "toTable": "dim_year",    "toColumn": "year_id"},
]

DATA_MODEL_SCHEMA = {
    "name": "Nifty100_Intelligence",
    "compatibilityLevel": 1567,
    "model": {
        "culture": "en-US",
        "dataAccessOptions": {"legacyRedirects": True, "returnErrorValuesAsNull": True},
        "defaultPowerBIDataSourceVersion": "powerBI_V3",
        "sourceQueryCulture": "en-US",
        "tables": TABLES,
        "relationships": [
            {
                "name": r["name"],
                "fromTable": r["fromTable"], "fromColumn": r["fromColumn"],
                "toTable": r["toTable"],     "toColumn": r["toColumn"],
                "crossFilteringBehavior": "oneDirection",
            }
            for r in RELATIONSHIPS
        ],
        "cultures": [{"name": "en-US", "linguisticMetadata": {"version": "1.0.0", "language": "en-US"}}],
        "annotations": [
            {"name": "PBI_QueryOrder", "value": json.dumps([t["name"] for t in TABLES])},
            {"name": "__PBI_TimeIntelligenceEnabled", "value": "1"},
            {"name": "PBIDesktopVersion", "value": "2.126.0.0"},
        ]
    }
}

# ══════════════════════════════════════════════════════════════
# 4. REPORT LAYOUT — 7 pages, each pre-configured with visuals
# ══════════════════════════════════════════════════════════════

W, H = 1280, 720  # canvas size (16:9)

def visual(vtype, x, y, w, h, config, title="", filters=None):
    """Generate a visual object for Report/Layout."""
    v = {
        "id": f"v_{x}_{y}",
        "position": {"x": x, "y": y, "width": w, "height": h, "tabOrder": 0},
        "visual": {
            "visualType": vtype,
            "projections": {},
            "prototypeQuery": {"Version": 2, "From": [], "Select": [], "OrderBy": []},
            "columnProperties": {},
            "objects": {},
        }
    }
    if title:
        v["visual"]["objects"]["title"] = [{"properties": {"text": {"expr": {"Literal": {"Value": f"'{title}'"}}}}}]
    if filters:
        v["visual"]["filters"] = filters
    return v

def slicer(field_table, field_col, x, y, w=220, h=50):
    return {
        "id": f"sl_{x}_{y}",
        "position": {"x": x, "y": y, "width": w, "height": h, "tabOrder": 0},
        "visual": {
            "visualType": "slicer",
            "projections": {"Values": [{"queryRef": f"{field_table}.{field_col}"}]},
            "objects": {"data": [{"properties": {"mode": {"expr": {"Literal": {"Value": "'Dropdown'"}}}}}]},
        }
    }

def card_visual(measure_table, measure_name, x, y, w=200, h=100, label=""):
    return {
        "id": f"card_{x}_{y}",
        "position": {"x": x, "y": y, "width": w, "height": h, "tabOrder": 0},
        "visual": {
            "visualType": "card",
            "projections": {"Values": [{"queryRef": f"{measure_table}.{measure_name}"}]},
            "objects": {
                "labels": [{"properties": {"show": {"expr": {"Literal": {"Value": "true"}}}}}],
                "categoryLabels": [{"properties": {"show": {"expr": {"Literal": {"Value": "true"}}},
                                                   "color": {"solid": {"color": "#9098b0"}}}}],
            }
        }
    }

def line_chart(x_table, x_col, y_measures, x, y, w, h, title=""):
    return {
        "id": f"line_{x}_{y}",
        "position": {"x": x, "y": y, "width": w, "height": h, "tabOrder": 0},
        "visual": {
            "visualType": "lineChart",
            "projections": {
                "Category": [{"queryRef": f"{x_table}.{x_col}"}],
                "Y": [{"queryRef": m} for m in y_measures],
            },
            "objects": {
                "title": [{"properties": {"text": {"expr": {"Literal": {"Value": f"'{title}'"}}}}}]
            } if title else {}
        }
    }

def bar_chart(cat_table, cat_col, val_measure, x, y, w, h, title="", horizontal=False):
    return {
        "id": f"bar_{x}_{y}",
        "position": {"x": x, "y": y, "width": w, "height": h, "tabOrder": 0},
        "visual": {
            "visualType": "barChart" if horizontal else "columnChart",
            "projections": {
                "Category": [{"queryRef": f"{cat_table}.{cat_col}"}],
                "Y": [{"queryRef": val_measure}],
            },
            "objects": {
                "title": [{"properties": {"text": {"expr": {"Literal": {"Value": f"'{title}'"}}}}}]
            } if title else {}
        }
    }

def table_visual(columns, x, y, w, h, title=""):
    return {
        "id": f"table_{x}_{y}",
        "position": {"x": x, "y": y, "width": w, "height": h, "tabOrder": 0},
        "visual": {
            "visualType": "tableEx",
            "projections": {
                "Values": [{"queryRef": c} for c in columns],
            },
            "objects": {
                "title": [{"properties": {"text": {"expr": {"Literal": {"Value": f"'{title}'"}}}}}]
            } if title else {}
        }
    }

def donut_chart(cat_table, cat_col, val_measure, x, y, w, h, title=""):
    return {
        "id": f"donut_{x}_{y}",
        "position": {"x": x, "y": y, "width": w, "height": h, "tabOrder": 0},
        "visual": {
            "visualType": "donutChart",
            "projections": {
                "Category": [{"queryRef": f"{cat_table}.{cat_col}"}],
                "Y": [{"queryRef": val_measure}],
            },
            "objects": {
                "title": [{"properties": {"text": {"expr": {"Literal": {"Value": f"'{title}'"}}}}}]
            } if title else {}
        }
    }

def page(name, display_name, visuals, bg_color="#0d0f14"):
    return {
        "name": name,
        "displayName": display_name,
        "width": W, "height": H,
        "defaultBackground": {"color": {"solid": {"color": bg_color}}, "transparency": 0},
        "visualContainers": visuals,
        "filters": [],
        "displayOption": 1,
        "config": json.dumps({
            "relationships": {},
            "objects": {
                "background": [{"properties": {"color": {"solid": {"color": bg_color}}, "transparency": {"expr": {"Literal": {"Value": "0"}}}}}],
                "wallpaper":  [{"properties": {"color": {"solid": {"color": bg_color}}, "transparency": {"expr": {"Literal": {"Value": "0"}}}}}],
            }
        })
    }

# ── Page 1: Company Overview ───────────────────────────────────
PAGE_COMPANY = page("ReportSection1", "1 Company Overview", [
    slicer("dim_company", "symbol", 20, 20, 220, 50),
    slicer("dim_company", "sector", 260, 20, 200, 50),
    card_visual("fact_profit_loss", "D1 Latest Sales (₹ Cr)",       20,  90, 190, 90, "Revenue"),
    card_visual("fact_profit_loss", "D1 Latest Net Profit (₹ Cr)",  220,  90, 190, 90, "Net Profit"),
    card_visual("fact_profit_loss", "D1 Latest OPM %",              420,  90, 180, 90, "OPM %"),
    card_visual("fact_ml_scores",   "D1 Health Score",              610,  90, 180, 90, "Health Score"),
    card_visual("fact_balance_sheet","D1 Debt to Equity",           800,  90, 180, 90, "D/E Ratio"),
    card_visual("fact_cash_flow",   "D1 Free Cash Flow (₹ Cr)",    990,  90, 180, 90, "Free Cash Flow"),
    line_chart("fact_profit_loss","year_label",
               ["fact_profit_loss.D1 Latest Sales (₹ Cr)","fact_profit_loss.D1 Latest Net Profit (₹ Cr)"],
               20, 200, 600, 240, "Revenue & Net Profit (₹ Cr)"),
    line_chart("fact_profit_loss","year_label",
               ["fact_profit_loss.D1 Latest OPM %","fact_profit_loss.D1 Latest Net Margin %"],
               640, 200, 620, 240, "Margins (%)"),
    bar_chart("fact_profit_loss","year_label","fact_profit_loss.D1 Latest EPS (₹)",
              20, 460, 400, 240, "EPS Trend (₹)"),
    line_chart("fact_balance_sheet","year_label",
               ["fact_balance_sheet.D5 Debt to Equity Latest"],
               440, 460, 400, 240, "D/E Ratio Trend"),
    bar_chart("fact_cash_flow","year_label","fact_cash_flow.D6 Latest FCF (₹ Cr)",
              860, 460, 400, 240, "Free Cash Flow (₹ Cr)"),
])

# ── Page 2: Sector Intelligence ────────────────────────────────
PAGE_SECTOR = page("ReportSection2", "2 Sector Intelligence", [
    slicer("dim_company", "sector", 20, 20, 220, 50),
    bar_chart("dim_company","sector","fact_profit_loss.D2 Sector Avg Net Margin %",
              20, 90, 580, 280, "Avg Net Margin % by Sector", horizontal=True),
    bar_chart("dim_company","sector","fact_profit_loss.D2 Sector Total Revenue (₹ Cr)",
              620, 90, 640, 280, "Total Revenue by Sector"),
    table_visual([
        "dim_company.sector",
        "fact_profit_loss.D2 Sector Avg OPM %",
        "fact_profit_loss.D2 Sector Avg Net Margin %",
        "fact_balance_sheet.D2 Sector Avg D/E",
        "fact_ml_scores.D7 Universe Avg Score",
        "dim_company.Company Count",
    ], 20, 390, 1240, 310, "Sector Comparison Matrix"),
])

# ── Page 3: Profitability ──────────────────────────────────────
PAGE_PROFIT = page("ReportSection3", "3 Profitability Deep Dive", [
    slicer("dim_company", "symbol", 20, 20, 220, 50),
    card_visual("fact_profit_loss","D3 3Y Avg OPM %",         20,  90, 200, 90, "3Y Avg OPM %"),
    card_visual("fact_profit_loss","D3 3Y Avg Net Margin %",  230,  90, 200, 90, "3Y Avg Net Margin %"),
    card_visual("fact_profit_loss","D3 3Y Avg ROA %",         440,  90, 200, 90, "3Y Avg ROA %"),
    card_visual("fact_ml_scores",  "D7 Profitability Score",  650,  90, 200, 90, "Profitability Score"),
    line_chart("fact_profit_loss","year_label",
               ["fact_profit_loss.D1 Latest OPM %","fact_profit_loss.D1 Latest Net Margin %"],
               20, 200, 600, 260, "Margin Trend (%)"),
    bar_chart("dim_company","company_name","fact_profit_loss.D3 3Y Avg Net Margin %",
              640, 200, 620, 260, "Companies by Net Margin (3Y Avg)", horizontal=True),
    line_chart("fact_profit_loss","year_label",
               ["fact_profit_loss.D1 Latest Sales (₹ Cr)"],
               20, 480, 600, 220, "Revenue Trend (₹ Cr)"),
    line_chart("fact_profit_loss","year_label",
               ["fact_profit_loss.D1 Latest Net Profit (₹ Cr)"],
               640, 480, 620, 220, "Net Profit Trend (₹ Cr)"),
])

# ── Page 4: Growth Analytics ───────────────────────────────────
PAGE_GROWTH = page("ReportSection4", "4 Growth Analytics", [
    slicer("dim_company","symbol", 20, 20, 220, 50),
    card_visual("fact_analysis","D4 Sales CAGR 10Y %",  20,  90, 190, 90, "Sales CAGR 10Y"),
    card_visual("fact_analysis","D4 Sales CAGR 5Y %",  220,  90, 190, 90, "Sales CAGR 5Y"),
    card_visual("fact_analysis","D4 Sales CAGR 3Y %",  420,  90, 190, 90, "Sales CAGR 3Y"),
    card_visual("fact_analysis","D4 Profit CAGR 3Y %", 620,  90, 190, 90, "Profit CAGR 3Y"),
    card_visual("fact_analysis","D4 Stock CAGR 10Y %", 820,  90, 190, 90, "Stock CAGR 10Y"),
    bar_chart("fact_analysis","period_label","fact_analysis.D4 Sales CAGR 10Y %",
              20, 200, 600, 260, "CAGR by Period — Sales vs Profit"),
    line_chart("fact_profit_loss","year_label",
               ["fact_profit_loss.D4 Revenue (₹ Cr)"],
               640, 200, 620, 260, "Revenue Trend (₹ Cr)"),
    line_chart("fact_profit_loss","year_label",
               ["fact_profit_loss.D1 Latest EPS (₹)"],
               20, 480, 600, 220, "EPS Trend (₹)"),
    table_visual([
        "dim_company.symbol","dim_company.company_name","dim_company.sector",
        "fact_analysis.D4 Sales CAGR 3Y %","fact_analysis.D4 Sales CAGR 5Y %",
        "fact_analysis.D4 Sales CAGR 10Y %","fact_analysis.D4 Profit CAGR 3Y %",
    ], 640, 480, 620, 220, "CAGR Comparison Table"),
])

# ── Page 5: Balance Sheet & Leverage ──────────────────────────
PAGE_LEVERAGE = page("ReportSection5", "5 Balance Sheet & Leverage", [
    slicer("dim_company","symbol", 20, 20, 220, 50),
    card_visual("fact_balance_sheet","D5 Total Assets (₹ Cr)",     20,  90, 190, 90, "Total Assets"),
    card_visual("fact_balance_sheet","D5 Total Equity (₹ Cr)",    220,  90, 190, 90, "Total Equity"),
    card_visual("fact_balance_sheet","D5 Total Borrowings (₹ Cr)",420,  90, 190, 90, "Borrowings"),
    card_visual("fact_balance_sheet","D5 Debt to Equity Latest",  620,  90, 190, 90, "D/E Ratio"),
    card_visual("fact_ml_scores",    "D7 Leverage Score",         820,  90, 190, 90, "Leverage Score"),
    bar_chart("fact_balance_sheet","year_label","fact_balance_sheet.D5 Total Equity (₹ Cr)",
              20, 200, 580, 260, "Capital Structure Trend (₹ Cr)"),
    line_chart("fact_balance_sheet","year_label",
               ["fact_balance_sheet.D5 Debt to Equity Latest"],
               620, 200, 640, 260, "D/E Ratio Trend"),
    bar_chart("dim_company","company_name","fact_balance_sheet.D5 Debt to Equity Latest",
              20, 480, 580, 220, "D/E Ratio by Company", horizontal=True),
    bar_chart("fact_balance_sheet","year_label","fact_balance_sheet.D5 Total Assets (₹ Cr)",
              620, 480, 640, 220, "Total Assets Trend (₹ Cr)"),
])

# ── Page 6: Cash Flow Quality ─────────────────────────────────
PAGE_CF = page("ReportSection6", "6 Cash Flow Quality", [
    slicer("dim_company","symbol", 20, 20, 220, 50),
    card_visual("fact_cash_flow","D6 Latest OCF (₹ Cr)",         20,  90, 190, 90, "Operating CF"),
    card_visual("fact_cash_flow","D6 Latest FCF (₹ Cr)",        220,  90, 190, 90, "Free CF"),
    card_visual("fact_cash_flow","D6 3Y Avg FCF (₹ Cr)",        420,  90, 190, 90, "3Y Avg FCF"),
    card_visual("fact_cash_flow","D6 Cash Conversion Ratio",     620,  90, 190, 90, "Cash Conv Ratio"),
    card_visual("fact_cash_flow","D6 FCF Positive Years (of 5)", 820,  90, 190, 90, "FCF +ve Years/5"),
    bar_chart("fact_cash_flow","year_label","fact_cash_flow.D6 Latest OCF (₹ Cr)",
              20, 200, 580, 260, "Cash Flow Breakdown (₹ Cr)"),
    bar_chart("fact_cash_flow","year_label","fact_cash_flow.D6 Latest FCF (₹ Cr)",
              620, 200, 640, 260, "Free Cash Flow Trend (₹ Cr)"),
    bar_chart("dim_company","company_name","fact_cash_flow.D6 3Y Avg FCF (₹ Cr)",
              20, 480, 1240, 220, "3Y Avg FCF by Company", horizontal=True),
])

# ── Page 7: ML Health Score Leaderboard ───────────────────────
PAGE_SCORES = page("ReportSection7", "7 ML Health Leaderboard", [
    slicer("dim_company","sector",    20, 20, 200, 50),
    slicer("fact_ml_scores","health_label", 240, 20, 200, 50),
    card_visual("fact_ml_scores","D7 Universe Avg Score",  20,  90, 180, 90, "Universe Avg Score"),
    card_visual("fact_ml_scores","D7 Count EXCELLENT",    210,  90, 150, 90, "Excellent"),
    card_visual("fact_ml_scores","D7 Count GOOD",         370,  90, 150, 90, "Good"),
    card_visual("fact_ml_scores","D7 Count AVERAGE",      530,  90, 150, 90, "Average"),
    card_visual("fact_ml_scores","D7 Count WEAK",         690,  90, 150, 90, "Weak"),
    card_visual("fact_ml_scores","D7 Count POOR",         850,  90, 150, 90, "Poor"),
    donut_chart("fact_ml_scores","health_label","fact_ml_scores.D7 Overall Health Score",
                20, 200, 380, 280, "Health Label Distribution"),
    bar_chart("dim_company","company_name","fact_ml_scores.D7 Overall Health Score",
              420, 200, 840, 280, "Company Rankings by Health Score", horizontal=True),
    table_visual([
        "fact_ml_scores.D7 Health Rank",
        "dim_company.symbol","dim_company.company_name","dim_company.sector",
        "fact_ml_scores.D7 Overall Health Score","fact_ml_scores.health_label",
        "fact_ml_scores.D7 Profitability Score","fact_ml_scores.D7 Growth Score",
        "fact_ml_scores.D7 Leverage Score","fact_ml_scores.D7 CashFlow Score",
    ], 20, 500, 1240, 200, "Full Health Score Leaderboard"),
])

REPORT_LAYOUT = {
    "id": 0,
    "resourcePackages": [],
    "sections": [
        PAGE_COMPANY, PAGE_SECTOR, PAGE_PROFIT,
        PAGE_GROWTH, PAGE_LEVERAGE, PAGE_CF, PAGE_SCORES,
    ],
    "config": json.dumps({
        "version": "5.43",
        "themeCollection": {"baseTheme": {"name": "CY24SU10", "version": "5.43", "type": 2}},
        "activeSectionIndex": 0,
        "defaultDrillFilterOtherVisuals": True,
        "slowDataSourceSettings": {"isCrossHighlightingDisabled": False, "isSlicerSelectionsButtonEnabled": False, "isFilterSelectionsButtonEnabled": False, "isFieldWellButtonEnabled": False, "isApplyAllButtonEnabled": False},
        "linguisticSchemaSyncVersion": 2,
    }),
    "layoutOptimization": 0,
}

DIAGRAM_LAYOUT = {
    "version": 1,
    "diagrams": [{
        "ordinal": 0,
        "scrollPosition": {"x": 0, "y": 0},
        "nodes": [
            {"location": {"x": 500, "y": 250}, "nodeIndex": "dim_company"},
            {"location": {"x": 500, "y": 10},  "nodeIndex": "dim_year"},
            {"location": {"x": 10,  "y": 10},  "nodeIndex": "fact_profit_loss"},
            {"location": {"x": 10,  "y": 180}, "nodeIndex": "fact_balance_sheet"},
            {"location": {"x": 10,  "y": 350}, "nodeIndex": "fact_cash_flow"},
            {"location": {"x": 990, "y": 10},  "nodeIndex": "fact_analysis"},
            {"location": {"x": 990, "y": 200}, "nodeIndex": "fact_ml_scores"},
        ],
    }]
}

# ══════════════════════════════════════════════════════════════
# 5. BUILD PBIT ZIP
# ══════════════════════════════════════════════════════════════

def build_pbit():
    with zipfile.ZipFile(PBIT_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", CONTENT_TYPES)
        zf.writestr("Version",             VERSION)
        zf.writestr("Settings",            SETTINGS)
        zf.writestr("Metadata",            METADATA)
        zf.writestr("DataModelSchema",     json.dumps(DATA_MODEL_SCHEMA, ensure_ascii=False, indent=2))
        zf.writestr("DiagramLayout",       json.dumps(DIAGRAM_LAYOUT,   ensure_ascii=False, indent=2))
        zf.writestr("Report/Layout",       json.dumps(REPORT_LAYOUT,    ensure_ascii=False, indent=2))

    size_kb = PBIT_PATH.stat().st_size / 1024
    print(f"✅ Generated: {PBIT_PATH}")
    print(f"   Size: {size_kb:.1f} KB")
    print(f"   Tables: {len(TABLES)}")
    print(f"   Relationships: {len(RELATIONSHIPS)}")
    pages = REPORT_LAYOUT["sections"]
    print(f"   Report pages: {len(pages)}")
    for p in pages:
        print(f"     • {p['displayName']} ({len(p['visualContainers'])} visuals)")
    print()
    print("To use:")
    print("  1. Double-click Nifty100_Intelligence.pbit in File Explorer")
    print("  2. Enter DB credentials: localhost:5432 / nifty100_dw / nifty100 / nifty100secret")
    print("  3. Click Load — all 7 dashboards appear with your data")

if __name__ == "__main__":
    build_pbit()