-- ============================================================
-- Nifty 100 Financial Intelligence — Star Schema DDL
-- PostgreSQL 15
-- Run order: this file sets up all tables. Load dim_ tables
-- first, then fact_ tables (FK dependencies).
-- ============================================================

-- ── Extensions ───────────────────────────────────────────────
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ── Drop in reverse FK order (safe re-run) ───────────────────
DROP TABLE IF EXISTS fact_ml_scores     CASCADE;
DROP TABLE IF EXISTS fact_pros_cons     CASCADE;
DROP TABLE IF EXISTS fact_analysis      CASCADE;
DROP TABLE IF EXISTS fact_cash_flow     CASCADE;
DROP TABLE IF EXISTS fact_balance_sheet CASCADE;
DROP TABLE IF EXISTS fact_profit_loss   CASCADE;
DROP TABLE IF EXISTS dim_health_label   CASCADE;
DROP TABLE IF EXISTS dim_year           CASCADE;
DROP TABLE IF EXISTS dim_sector         CASCADE;
DROP TABLE IF EXISTS dim_company        CASCADE;

-- ============================================================
-- DIMENSION TABLES
-- ============================================================

CREATE TABLE dim_company (
    symbol          VARCHAR(20)  PRIMARY KEY,
    company_name    VARCHAR(200) NOT NULL,
    sector          VARCHAR(80),
    sub_sector      VARCHAR(80),
    company_logo    TEXT,
    website         TEXT,
    chart_link      TEXT,
    nse_url         TEXT,
    bse_url         TEXT,
    face_value      NUMERIC(10,2),
    book_value      NUMERIC(12,2),
    roce_pct        NUMERIC(8,2),   -- Return on Capital Employed %
    roe_pct         NUMERIC(8,2),   -- Return on Equity %
    about_company   TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);
COMMENT ON TABLE  dim_company IS 'Company master: 92 Nifty 100 companies';
COMMENT ON COLUMN dim_company.symbol IS 'NSE ticker used as PK across all tables (e.g. TCS, HDFCBANK)';

-- ─────────────────────────────────────────────────────────────
CREATE TABLE dim_sector (
    sector_id   SERIAL       PRIMARY KEY,
    sector_name VARCHAR(80)  NOT NULL UNIQUE,
    description TEXT
);
COMMENT ON TABLE dim_sector IS 'Sector master — IT, Banking, NBFC, Energy, Auto, Pharma, etc.';

-- ─────────────────────────────────────────────────────────────
CREATE TABLE dim_year (
    year_id      SERIAL       PRIMARY KEY,
    year_label   VARCHAR(20)  NOT NULL UNIQUE,  -- 'Mar 2024', 'TTM', etc.
    fiscal_year  SMALLINT,                       -- 2024
    month        VARCHAR(3),                     -- 'Mar'
    is_ttm       BOOLEAN      DEFAULT FALSE,
    is_partial   BOOLEAN      DEFAULT FALSE,     -- 9m / 15m periods
    sort_order   INT          NOT NULL           -- YYYYMM for ordering
);
COMMENT ON TABLE  dim_year IS 'Fiscal period dimension. sort_order enables correct time-series ordering.';
COMMENT ON COLUMN dim_year.sort_order IS 'YYYYMM integer for correct time-series ordering. TTM = 999999.';

-- ─────────────────────────────────────────────────────────────
CREATE TABLE dim_health_label (
    label_id    SERIAL       PRIMARY KEY,
    label_name  VARCHAR(20)  NOT NULL UNIQUE,   -- EXCELLENT / GOOD / AVERAGE / WEAK / POOR
    min_score   NUMERIC(5,2) NOT NULL,
    max_score   NUMERIC(5,2) NOT NULL,
    color_hex   VARCHAR(7)   NOT NULL           -- '#2ECC71'
);
COMMENT ON TABLE dim_health_label IS 'ML health score bands for company classification';

INSERT INTO dim_health_label (label_name, min_score, max_score, color_hex) VALUES
    ('EXCELLENT', 80,  100, '#1DB954'),
    ('GOOD',      60,   80, '#2ECC71'),
    ('AVERAGE',   40,   60, '#F39C12'),
    ('WEAK',      20,   40, '#E74C3C'),
    ('POOR',       0,   20, '#922B21');

-- ============================================================
-- FACT TABLES
-- ============================================================

CREATE TABLE fact_profit_loss (
    id                      BIGSERIAL    PRIMARY KEY,
    symbol                  VARCHAR(20)  NOT NULL REFERENCES dim_company(symbol),
    year_id                 INT          NOT NULL REFERENCES dim_year(year_id),
    year_label              VARCHAR(20)  NOT NULL,   -- denormalized for easy querying

    -- Raw financials (₹ Crore)
    sales                   NUMERIC(16,2),
    expenses                NUMERIC(16,2),
    operating_profit        NUMERIC(16,2),
    opm_pct                 NUMERIC(8,2),            -- Operating Profit Margin %
    other_income            NUMERIC(16,2),
    interest                NUMERIC(16,2),
    depreciation            NUMERIC(16,2),
    profit_before_tax       NUMERIC(16,2),
    tax_pct                 NUMERIC(8,2),
    net_profit              NUMERIC(16,2),
    eps                     NUMERIC(12,2),            -- Earnings Per Share (₹)
    dividend_payout_pct     NUMERIC(8,2),

    -- Computed columns
    net_profit_margin_pct   NUMERIC(8,2),            -- net_profit / sales * 100
    expense_ratio_pct       NUMERIC(8,2),            -- expenses / sales * 100
    interest_coverage       NUMERIC(10,2),           -- operating_profit / interest
    asset_turnover          NUMERIC(10,4),           -- sales / total_assets
    return_on_assets        NUMERIC(8,2),            -- net_profit / total_assets * 100

    created_at              TIMESTAMPTZ  DEFAULT NOW(),
    UNIQUE (symbol, year_id)
);
COMMENT ON TABLE fact_profit_loss IS 'Annual P&L per company per fiscal year. All amounts in ₹ Crore.';

-- ─────────────────────────────────────────────────────────────
CREATE TABLE fact_balance_sheet (
    id                  BIGSERIAL    PRIMARY KEY,
    symbol              VARCHAR(20)  NOT NULL REFERENCES dim_company(symbol),
    year_id             INT          NOT NULL REFERENCES dim_year(year_id),
    year_label          VARCHAR(20)  NOT NULL,

    -- Liabilities side (₹ Crore)
    equity_capital      NUMERIC(16,2),
    reserves            NUMERIC(16,2),
    total_equity        NUMERIC(16,2),               -- equity_capital + reserves
    borrowings          NUMERIC(16,2),
    other_liabilities   NUMERIC(16,2),
    total_liabilities   NUMERIC(16,2),

    -- Assets side (₹ Crore)
    fixed_assets        NUMERIC(16,2),
    cwip                NUMERIC(16,2),               -- Capital Work In Progress
    investments         NUMERIC(16,2),
    other_assets        NUMERIC(16,2),
    total_assets        NUMERIC(16,2),

    -- Computed
    debt_to_equity      NUMERIC(10,4),               -- borrowings / total_equity
    equity_ratio        NUMERIC(10,4),               -- total_equity / total_assets

    created_at          TIMESTAMPTZ  DEFAULT NOW(),
    UNIQUE (symbol, year_id)
);
COMMENT ON TABLE fact_balance_sheet IS 'Annual balance sheet per company. All amounts in ₹ Crore.';

-- ─────────────────────────────────────────────────────────────
CREATE TABLE fact_cash_flow (
    id                      BIGSERIAL    PRIMARY KEY,
    symbol                  VARCHAR(20)  NOT NULL REFERENCES dim_company(symbol),
    year_id                 INT          NOT NULL REFERENCES dim_year(year_id),
    year_label              VARCHAR(20)  NOT NULL,

    -- Raw (₹ Crore)
    operating_activity      NUMERIC(16,2),
    investing_activity      NUMERIC(16,2),
    financing_activity      NUMERIC(16,2),
    net_cash_flow           NUMERIC(16,2),

    -- Computed
    free_cash_flow          NUMERIC(16,2),           -- operating + investing
    cash_conversion_ratio   NUMERIC(10,4),           -- operating / net_profit

    created_at              TIMESTAMPTZ  DEFAULT NOW(),
    UNIQUE (symbol, year_id)
);
COMMENT ON TABLE fact_cash_flow IS 'Annual cash flow statement per company. All amounts in ₹ Crore.';

-- ─────────────────────────────────────────────────────────────
CREATE TABLE fact_analysis (
    id                              BIGSERIAL    PRIMARY KEY,
    symbol                          VARCHAR(20)  NOT NULL REFERENCES dim_company(symbol),
    period_label                    VARCHAR(10)  NOT NULL,  -- '10Y', '5Y', '3Y', 'TTM'

    compounded_sales_growth_pct     NUMERIC(8,2),
    compounded_profit_growth_pct    NUMERIC(8,2),
    stock_price_cagr_pct            NUMERIC(8,2),
    roe_pct                         NUMERIC(8,2),

    created_at                      TIMESTAMPTZ  DEFAULT NOW(),
    UNIQUE (symbol, period_label)
);
COMMENT ON TABLE fact_analysis IS 'CAGR and growth metrics per company per period (10Y/5Y/3Y/TTM).';

-- ─────────────────────────────────────────────────────────────
CREATE TABLE fact_ml_scores (
    id                  BIGSERIAL    PRIMARY KEY,
    symbol              VARCHAR(20)  NOT NULL REFERENCES dim_company(symbol),
    computed_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    overall_score       NUMERIC(5,2),                -- 0-100
    profitability_score NUMERIC(5,2),
    growth_score        NUMERIC(5,2),
    leverage_score      NUMERIC(5,2),
    cashflow_score      NUMERIC(5,2),
    dividend_score      NUMERIC(5,2),
    trend_score         NUMERIC(5,2),

    health_label        VARCHAR(20)  REFERENCES dim_health_label(label_name),

    model_version       VARCHAR(20)  DEFAULT 'v1.0',
    created_at          TIMESTAMPTZ  DEFAULT NOW()
);
COMMENT ON TABLE fact_ml_scores IS 'ML-generated company health scores. One row per company per scoring run.';

-- ─────────────────────────────────────────────────────────────
CREATE TABLE fact_pros_cons (
    id              BIGSERIAL    PRIMARY KEY,
    symbol          VARCHAR(20)  NOT NULL REFERENCES dim_company(symbol),
    is_pro          BOOLEAN      NOT NULL,           -- TRUE = pro, FALSE = con
    category        VARCHAR(80),
    insight_text    TEXT         NOT NULL,
    source          VARCHAR(20)  DEFAULT 'MANUAL',   -- MANUAL / ML
    confidence      NUMERIC(5,2),                    -- 0-100, for ML-sourced
    generated_at    TIMESTAMPTZ  DEFAULT NOW()
);
COMMENT ON TABLE fact_pros_cons IS 'Pros and cons per company. Sourced from manual curation or ML generation.';

-- ─────────────────────────────────────────────────────────────
CREATE TABLE documents (
    id                  BIGSERIAL    PRIMARY KEY,
    symbol              VARCHAR(20)  NOT NULL REFERENCES dim_company(symbol),
    report_year         SMALLINT     NOT NULL,
    annual_report_url   TEXT         NOT NULL,
    created_at          TIMESTAMPTZ  DEFAULT NOW(),
    UNIQUE (symbol, report_year)
);
COMMENT ON TABLE documents IS 'BSE annual report PDF links per company per year.';
