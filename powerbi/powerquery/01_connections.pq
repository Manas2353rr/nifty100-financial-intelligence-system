// ============================================================
// Power Query M — Nifty 100 Data Warehouse Connection
// ============================================================
// HOW TO USE:
//   1. Open Power BI Desktop
//   2. Home → Transform Data → Advanced Editor
//   3. Paste each section below as a separate Query
//   4. Set credentials: Database → PostgreSQL →
//      Server: localhost:5432, Database: nifty100_dw
//      User: nifty100 / Password: nifty100secret
// ============================================================


// ── SHARED PARAMETERS ────────────────────────────────────────
// Create these as Parameters in Power BI before adding queries:
//   PG_Server   = "localhost"
//   PG_Port     = "5432"
//   PG_Database = "nifty100_dw"


// ════════════════════════════════════════════════════════════
// QUERY 1: dim_company
// ════════════════════════════════════════════════════════════
let
    Source = PostgreSQL.Database(
        PG_Server & ":" & PG_Port,
        PG_Database,
        [Query="
            SELECT
                symbol,
                company_name,
                sector,
                sub_sector,
                company_logo,
                website,
                chart_link,
                nse_url,
                bse_url,
                face_value,
                book_value,
                roce_pct,
                roe_pct,
                about_company
            FROM dim_company
            ORDER BY company_name
        "]
    ),
    #"Changed Types" = Table.TransformColumnTypes(Source, {
        {"symbol",       type text},
        {"company_name", type text},
        {"sector",       type text},
        {"sub_sector",   type text},
        {"face_value",   type number},
        {"book_value",   type number},
        {"roce_pct",     type number},
        {"roe_pct",      type number}
    })
in
    #"Changed Types"


// ════════════════════════════════════════════════════════════
// QUERY 2: dim_year
// ════════════════════════════════════════════════════════════
let
    Source = PostgreSQL.Database(
        PG_Server & ":" & PG_Port,
        PG_Database,
        [Query="
            SELECT
                year_id,
                year_label,
                fiscal_year,
                month,
                is_ttm,
                is_partial,
                sort_order
            FROM dim_year
            ORDER BY sort_order
        "]
    ),
    #"Changed Types" = Table.TransformColumnTypes(Source, {
        {"year_id",     Int64.Type},
        {"year_label",  type text},
        {"fiscal_year", Int64.Type},
        {"month",       type text},
        {"is_ttm",      type logical},
        {"is_partial",  type logical},
        {"sort_order",  Int64.Type}
    }),
    // Add a display label that puts TTM last
    #"Added Sort Label" = Table.AddColumn(
        #"Changed Types", "display_label",
        each if [is_ttm] then "TTM" else [year_label],
        type text
    )
in
    #"Added Sort Label"


// ════════════════════════════════════════════════════════════
// QUERY 3: fact_profit_loss
// ════════════════════════════════════════════════════════════
let
    Source = PostgreSQL.Database(
        PG_Server & ":" & PG_Port,
        PG_Database,
        [Query="
            SELECT
                fpl.symbol,
                fpl.year_id,
                fpl.year_label,
                fpl.sales,
                fpl.expenses,
                fpl.operating_profit,
                fpl.opm_pct,
                fpl.other_income,
                fpl.interest,
                fpl.depreciation,
                fpl.profit_before_tax,
                fpl.tax_pct,
                fpl.net_profit,
                fpl.eps,
                fpl.dividend_payout_pct,
                fpl.net_profit_margin_pct,
                fpl.expense_ratio_pct,
                fpl.interest_coverage,
                fpl.asset_turnover,
                fpl.return_on_assets,
                dy.sort_order,
                dy.fiscal_year,
                dy.is_ttm
            FROM fact_profit_loss fpl
            JOIN dim_year dy ON fpl.year_id = dy.year_id
            ORDER BY fpl.symbol, dy.sort_order
        "]
    ),
    #"Changed Types" = Table.TransformColumnTypes(Source, {
        {"symbol",                 type text},
        {"year_id",                Int64.Type},
        {"year_label",             type text},
        {"sales",                  type number},
        {"expenses",               type number},
        {"operating_profit",       type number},
        {"opm_pct",                type number},
        {"other_income",           type number},
        {"interest",               type number},
        {"depreciation",           type number},
        {"profit_before_tax",      type number},
        {"tax_pct",                type number},
        {"net_profit",             type number},
        {"eps",                    type number},
        {"dividend_payout_pct",    type number},
        {"net_profit_margin_pct",  type number},
        {"expense_ratio_pct",      type number},
        {"interest_coverage",      type number},
        {"asset_turnover",         type number},
        {"return_on_assets",       type number},
        {"sort_order",             Int64.Type},
        {"fiscal_year",            Int64.Type},
        {"is_ttm",                 type logical}
    })
in
    #"Changed Types"


// ════════════════════════════════════════════════════════════
// QUERY 4: fact_balance_sheet
// ════════════════════════════════════════════════════════════
let
    Source = PostgreSQL.Database(
        PG_Server & ":" & PG_Port,
        PG_Database,
        [Query="
            SELECT
                fbs.symbol,
                fbs.year_id,
                fbs.year_label,
                fbs.equity_capital,
                fbs.reserves,
                fbs.total_equity,
                fbs.borrowings,
                fbs.other_liabilities,
                fbs.total_liabilities,
                fbs.fixed_assets,
                fbs.cwip,
                fbs.investments,
                fbs.other_assets,
                fbs.total_assets,
                fbs.debt_to_equity,
                fbs.equity_ratio,
                dy.sort_order,
                dy.fiscal_year,
                dy.is_ttm
            FROM fact_balance_sheet fbs
            JOIN dim_year dy ON fbs.year_id = dy.year_id
            ORDER BY fbs.symbol, dy.sort_order
        "]
    ),
    #"Changed Types" = Table.TransformColumnTypes(Source, {
        {"symbol",            type text},
        {"year_id",           Int64.Type},
        {"year_label",        type text},
        {"equity_capital",    type number},
        {"reserves",          type number},
        {"total_equity",      type number},
        {"borrowings",        type number},
        {"other_liabilities", type number},
        {"total_liabilities", type number},
        {"fixed_assets",      type number},
        {"cwip",              type number},
        {"investments",       type number},
        {"other_assets",      type number},
        {"total_assets",      type number},
        {"debt_to_equity",    type number},
        {"equity_ratio",      type number},
        {"sort_order",        Int64.Type},
        {"fiscal_year",       Int64.Type},
        {"is_ttm",            type logical}
    })
in
    #"Changed Types"


// ════════════════════════════════════════════════════════════
// QUERY 5: fact_cash_flow
// ════════════════════════════════════════════════════════════
let
    Source = PostgreSQL.Database(
        PG_Server & ":" & PG_Port,
        PG_Database,
        [Query="
            SELECT
                fcf.symbol,
                fcf.year_id,
                fcf.year_label,
                fcf.operating_activity,
                fcf.investing_activity,
                fcf.financing_activity,
                fcf.net_cash_flow,
                fcf.free_cash_flow,
                fcf.cash_conversion_ratio,
                dy.sort_order,
                dy.fiscal_year,
                dy.is_ttm
            FROM fact_cash_flow fcf
            JOIN dim_year dy ON fcf.year_id = dy.year_id
            ORDER BY fcf.symbol, dy.sort_order
        "]
    ),
    #"Changed Types" = Table.TransformColumnTypes(Source, {
        {"symbol",               type text},
        {"year_id",              Int64.Type},
        {"year_label",           type text},
        {"operating_activity",   type number},
        {"investing_activity",   type number},
        {"financing_activity",   type number},
        {"net_cash_flow",        type number},
        {"free_cash_flow",       type number},
        {"cash_conversion_ratio",type number},
        {"sort_order",           Int64.Type},
        {"fiscal_year",          Int64.Type},
        {"is_ttm",               type logical}
    })
in
    #"Changed Types"


// ════════════════════════════════════════════════════════════
// QUERY 6: fact_analysis
// ════════════════════════════════════════════════════════════
let
    Source = PostgreSQL.Database(
        PG_Server & ":" & PG_Port,
        PG_Database,
        [Query="
            SELECT
                symbol,
                period_label,
                compounded_sales_growth_pct,
                compounded_profit_growth_pct,
                stock_price_cagr_pct,
                roe_pct
            FROM fact_analysis
            ORDER BY symbol, period_label
        "]
    ),
    #"Changed Types" = Table.TransformColumnTypes(Source, {
        {"symbol",                        type text},
        {"period_label",                  type text},
        {"compounded_sales_growth_pct",   type number},
        {"compounded_profit_growth_pct",  type number},
        {"stock_price_cagr_pct",          type number},
        {"roe_pct",                       type number}
    }),
    // Add sort order for period (10Y < 5Y < 3Y < TTM < 1Y)
    #"Added Period Sort" = Table.AddColumn(
        #"Changed Types", "period_sort",
        each if [period_label] = "10Y" then 1
             else if [period_label] = "5Y"  then 2
             else if [period_label] = "3Y"  then 3
             else if [period_label] = "TTM" then 4
             else 5,
        Int64.Type
    )
in
    #"Added Period Sort"


// ════════════════════════════════════════════════════════════
// QUERY 7: fact_ml_scores  (latest run per company)
// ════════════════════════════════════════════════════════════
let
    Source = PostgreSQL.Database(
        PG_Server & ":" & PG_Port,
        PG_Database,
        [Query="
            SELECT DISTINCT ON (symbol)
                symbol,
                overall_score,
                profitability_score,
                growth_score,
                leverage_score,
                cashflow_score,
                dividend_score,
                trend_score,
                health_label,
                computed_at
            FROM fact_ml_scores
            ORDER BY symbol, computed_at DESC
        "]
    ),
    #"Changed Types" = Table.TransformColumnTypes(Source, {
        {"symbol",               type text},
        {"overall_score",        type number},
        {"profitability_score",  type number},
        {"growth_score",         type number},
        {"leverage_score",       type number},
        {"cashflow_score",       type number},
        {"dividend_score",       type number},
        {"trend_score",          type number},
        {"health_label",         type text},
        {"computed_at",          type datetimezone}
    })
in
    #"Changed Types"


// ════════════════════════════════════════════════════════════
// QUERY 8: fact_pros_cons
// ════════════════════════════════════════════════════════════
let
    Source = PostgreSQL.Database(
        PG_Server & ":" & PG_Port,
        PG_Database,
        [Query="
            SELECT
                symbol,
                is_pro,
                insight_text,
                source,
                generated_at
            FROM fact_pros_cons
            ORDER BY symbol, is_pro DESC
        "]
    ),
    #"Added Type Column" = Table.AddColumn(
        Source, "insight_type",
        each if [is_pro] = true then "Pro" else "Con",
        type text
    )
in
    #"Added Type Column"


// ════════════════════════════════════════════════════════════
// QUERY 9: Sector Summary  (pre-aggregated for Dashboard 2)
// ════════════════════════════════════════════════════════════
let
    Source = PostgreSQL.Database(
        PG_Server & ":" & PG_Port,
        PG_Database,
        [Query="
            SELECT
                dc.sector,
                COUNT(DISTINCT dc.symbol)                           AS company_count,
                ROUND(AVG(fpl.net_profit_margin_pct)::numeric, 2)  AS avg_net_margin,
                ROUND(AVG(fpl.opm_pct)::numeric, 2)                AS avg_opm,
                ROUND(AVG(fbs.debt_to_equity)::numeric, 4)         AS avg_dte,
                ROUND(AVG(fml.overall_score)::numeric, 2)          AS avg_health_score,
                SUM(fpl.sales)                                      AS total_revenue,
                SUM(fpl.net_profit)                                 AS total_net_profit
            FROM dim_company dc
            LEFT JOIN fact_profit_loss fpl
                ON dc.symbol = fpl.symbol
                AND fpl.year_label = (
                    SELECT year_label FROM fact_profit_loss
                    WHERE symbol = dc.symbol
                    ORDER BY (CASE WHEN year_label = 'TTM' THEN 999999
                              ELSE sort_order END) DESC
                    LIMIT 1
                )
            LEFT JOIN fact_balance_sheet fbs
                ON dc.symbol = fbs.symbol AND fbs.year_id = fpl.year_id
            LEFT JOIN (
                SELECT DISTINCT ON (symbol) symbol, overall_score
                FROM fact_ml_scores ORDER BY symbol, computed_at DESC
            ) fml ON dc.symbol = fml.symbol
            WHERE dc.sector IS NOT NULL
            GROUP BY dc.sector
            ORDER BY total_revenue DESC NULLS LAST
        "]
    )
in
    Source
