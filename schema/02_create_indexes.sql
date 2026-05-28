-- ============================================================
-- Nifty 100 — Performance Indexes
-- Run after 01_create_schema.sql and after data is loaded
-- ============================================================

-- dim_company
CREATE INDEX IF NOT EXISTS idx_dim_company_sector     ON dim_company(sector);
CREATE INDEX IF NOT EXISTS idx_dim_company_sub_sector ON dim_company(sub_sector);

-- dim_year
CREATE INDEX IF NOT EXISTS idx_dim_year_sort_order    ON dim_year(sort_order);
CREATE INDEX IF NOT EXISTS idx_dim_year_fiscal_year   ON dim_year(fiscal_year);
CREATE INDEX IF NOT EXISTS idx_dim_year_is_ttm        ON dim_year(is_ttm);

-- fact_profit_loss — most queried fact table
CREATE INDEX IF NOT EXISTS idx_fpl_symbol             ON fact_profit_loss(symbol);
CREATE INDEX IF NOT EXISTS idx_fpl_year_id            ON fact_profit_loss(year_id);
CREATE INDEX IF NOT EXISTS idx_fpl_symbol_year        ON fact_profit_loss(symbol, year_id);
CREATE INDEX IF NOT EXISTS idx_fpl_year_label         ON fact_profit_loss(year_label);

-- fact_balance_sheet
CREATE INDEX IF NOT EXISTS idx_fbs_symbol             ON fact_balance_sheet(symbol);
CREATE INDEX IF NOT EXISTS idx_fbs_year_id            ON fact_balance_sheet(year_id);
CREATE INDEX IF NOT EXISTS idx_fbs_symbol_year        ON fact_balance_sheet(symbol, year_id);

-- fact_cash_flow
CREATE INDEX IF NOT EXISTS idx_fcf_symbol             ON fact_cash_flow(symbol);
CREATE INDEX IF NOT EXISTS idx_fcf_year_id            ON fact_cash_flow(year_id);
CREATE INDEX IF NOT EXISTS idx_fcf_symbol_year        ON fact_cash_flow(symbol, year_id);

-- fact_analysis
CREATE INDEX IF NOT EXISTS idx_fan_symbol             ON fact_analysis(symbol);
CREATE INDEX IF NOT EXISTS idx_fan_period             ON fact_analysis(period_label);

-- fact_ml_scores — latest score per company lookup
CREATE INDEX IF NOT EXISTS idx_fml_symbol             ON fact_ml_scores(symbol);
CREATE INDEX IF NOT EXISTS idx_fml_computed_at        ON fact_ml_scores(computed_at DESC);
CREATE INDEX IF NOT EXISTS idx_fml_health_label       ON fact_ml_scores(health_label);

-- fact_pros_cons
CREATE INDEX IF NOT EXISTS idx_fpc_symbol             ON fact_pros_cons(symbol);
CREATE INDEX IF NOT EXISTS idx_fpc_is_pro             ON fact_pros_cons(is_pro);

-- documents
CREATE INDEX IF NOT EXISTS idx_doc_symbol             ON documents(symbol);
CREATE INDEX IF NOT EXISTS idx_doc_year               ON documents(report_year);
