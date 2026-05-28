"""
ETL Script 02 — Clean & Transform
===================================
Reads raw CSVs from data/raw/, applies all cleaning rules, computes
derived metrics, and saves clean CSVs to data/clean/.

Key transformations:
  • Year normalization   — 'Mar-24' / 'Mar 2024' / '2024' / '2024.5' / 'TTM' → canonical form
  • Analysis parsing     — '10 Years: 21%' → period='10Y', value_pct=21.0
  • Null normalization   — 'NULL', 'Null', 'None', '' → NaN
  • Numeric coercion     — string numbers → float/int
  • Computed columns     — debt_to_equity, margins, FCF, interest_coverage, etc.
  • Sector mapping       — all 92 company IDs classified into sectors

Usage:
    python etl/02_clean_and_transform.py
"""

import re
import sys
import numpy as np
import pandas as pd
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────
ROOT      = Path(__file__).resolve().parent.parent
RAW_CSV   = ROOT / "data" / "raw"
CLEAN_CSV = ROOT / "data" / "clean"
CLEAN_CSV.mkdir(parents=True, exist_ok=True)

# ── Null sentinel values ─────────────────────────────────────────────────────
NULL_VALUES = {"NULL", "Null", "null", "None", "none", "NA", "N/A", "n/a", "", "#N/A"}

# ═══════════════════════════════════════════════════════════════════════════════
# YEAR NORMALIZATION
# ═══════════════════════════════════════════════════════════════════════════════
# All unique year formats found in the source data:
#   'Mar-24', 'Mar-13' ... 'Mar-24'   → 'Mar 2024'
#   'Mar 2024', 'Dec 2023', 'Jun 2013' → already canonical, keep
#   'Mar 2016 9m'                      → 'Mar 2016' (9-month partial year)
#   'Mar 2023 15'                      → 'Mar 2023' (15-month period)
#   '2024'                             → 'Mar 2024' (bare year, assume Mar)
#   '2024.5'                           → 'Sep 2024' (0.5 = H2 = Sep)
#   'TTM'                              → 'TTM'

MONTH_SHORT_MAP = {
    "jan": "Jan", "feb": "Feb", "mar": "Mar", "apr": "Apr",
    "may": "May", "jun": "Jun", "jul": "Jul", "aug": "Aug",
    "sep": "Sep", "oct": "Oct", "nov": "Nov", "dec": "Dec",
}

HALF_YEAR_MONTH = {0: "Mar", 5: "Sep"}  # .0 = Mar/end of FY, .5 = Sep

def normalize_year(raw: str) -> dict:
    """
    Returns a dict with:
        year_label  : str   canonical display label  e.g. 'Mar 2024'
        fiscal_year : int   the fiscal year integer  e.g. 2024
        month       : str   3-letter month           e.g. 'Mar'
        is_ttm      : bool
        is_partial  : bool  9m / 15m partial periods
        sort_order  : int   for time-series ordering (YYYYMM int)
    """
    if pd.isna(raw) or str(raw).strip() == "":
        return _null_year()

    s = str(raw).strip()

    # TTM
    if s.upper() == "TTM":
        return {
            "year_label": "TTM", "fiscal_year": 9999,
            "month": "TTM", "is_ttm": True,
            "is_partial": False, "sort_order": 999999,
        }

    # Bare float year e.g. 2024.5 → Sep 2024, 2024.0 → Mar 2024
    try:
        fval = float(s)
        if 2000 <= int(fval) <= 2030:
            dec = round(fval % 1, 1)
            mon = HALF_YEAR_MONTH.get(int(dec * 10), "Mar")
            yr  = int(fval)
            return _make_year(mon, yr, False)
    except ValueError:
        pass

    # Bare integer year e.g. '2024' → 'Mar 2024'
    if re.fullmatch(r"\d{4}", s):
        return _make_year("Mar", int(s), False)

    # Mar-24 style (abbreviated year)
    m = re.fullmatch(r"([A-Za-z]{3})-(\d{2})", s)
    if m:
        mon_raw, yr2 = m.groups()
        mon = MONTH_SHORT_MAP.get(mon_raw.lower(), mon_raw.capitalize())
        yr  = 2000 + int(yr2)
        return _make_year(mon, yr, False)

    # 'Mar 2024' / 'Dec 2023' / 'Sep 2024' / 'Jun 2013'
    m = re.fullmatch(r"([A-Za-z]{3})\s+(\d{4})", s)
    if m:
        mon_raw, yr_str = m.groups()
        mon = MONTH_SHORT_MAP.get(mon_raw.lower(), mon_raw.capitalize())
        return _make_year(mon, int(yr_str), False)

    # 'Mar 2016 9m' or 'Mar 2023 15'  — partial year annotation
    m = re.match(r"([A-Za-z]{3})\s+(\d{4})\s+(\d+)", s)
    if m:
        mon_raw, yr_str, _ = m.groups()
        mon = MONTH_SHORT_MAP.get(mon_raw.lower(), mon_raw.capitalize())
        return _make_year(mon, int(yr_str), True)

    # Fallback — keep as-is with unknown sort
    return {
        "year_label": s, "fiscal_year": None,
        "month": None, "is_ttm": False,
        "is_partial": True, "sort_order": 0,
    }


def _make_year(mon: str, yr: int, is_partial: bool) -> dict:
    MONTH_NUM = {
        "Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
        "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12,
    }
    sort = yr * 100 + MONTH_NUM.get(mon, 0)
    return {
        "year_label": f"{mon} {yr}",
        "fiscal_year": yr,
        "month": mon,
        "is_ttm": False,
        "is_partial": is_partial,
        "sort_order": sort,
    }


def _null_year() -> dict:
    return {
        "year_label": None, "fiscal_year": None,
        "month": None, "is_ttm": False,
        "is_partial": False, "sort_order": None,
    }


def apply_year_columns(df: pd.DataFrame, col: str = "year") -> pd.DataFrame:
    """Expand the raw year column into structured year columns in-place."""
    parsed = df[col].apply(normalize_year).apply(pd.Series)
    df = df.drop(columns=[col])
    df = pd.concat([parsed, df], axis=1)
    return df


# ═══════════════════════════════════════════════════════════════════════════════
# ANALYSIS TABLE — parse '10 Years: 21%' strings
# ═══════════════════════════════════════════════════════════════════════════════
PERIOD_MAP = {
    "10 years": "10Y", "10y": "10Y",
    "5 years":  "5Y",  "5y":  "5Y",
    "3 years":  "3Y",  "3y":  "3Y",
    "ttm":      "TTM",
    "1 year":   "1Y",  "1y":  "1Y",
    "last year":"1Y",                 # 'LAST YEAR' in raw data = 1Y ROE snapshot
}

def parse_growth_string(s: str):
    """'10 Years: 21%' → ('10Y', 21.0).  Returns (None, None) on failure."""
    if pd.isna(s) or str(s).strip() in NULL_VALUES:
        return None, None
    s = str(s).strip()
    # e.g. '10 Years: 21%' or '5 Years:       24%' or 'TTM:            43%'
    m = re.match(r"([^:]+):\s*(-?\d+(?:\.\d+)?)\s*%", s, re.IGNORECASE)
    if not m:
        return None, None
    period_raw = m.group(1).strip().lower()
    pct        = float(m.group(2))
    period     = PERIOD_MAP.get(period_raw, period_raw.upper())
    return period, pct


def expand_analysis(df: pd.DataFrame) -> pd.DataFrame:
    """
    Original analysis table has one row per company per metric per period,
    all crammed into 4 columns as strings. Expand into a proper tidy table:
    one row per (company_id, period, metric).
    """
    metric_cols = [
        ("compounded_sales_growth",   "compounded_sales_growth_pct"),
        ("compounded_profit_growth",  "compounded_profit_growth_pct"),
        ("stock_price_cagr",          "stock_price_cagr_pct"),
        ("roe",                       "roe_pct"),
    ]

    rows = []
    for _, row in df.iterrows():
        company_id = row["company_id"]
        for src_col, dst_col in metric_cols:
            period, pct = parse_growth_string(row.get(src_col))
            if period is not None:
                rows.append({
                    "company_id": company_id,
                    "period":     period,
                    "metric":     dst_col,
                    "value_pct":  pct,
                })

    long_df = pd.DataFrame(rows)

    # Pivot to wide: one row per (company_id, period)
    wide_df = long_df.pivot_table(
        index=["company_id", "period"],
        columns="metric",
        values="value_pct",
        aggfunc="first",
    ).reset_index()
    wide_df.columns.name = None

    # Ensure all expected columns exist
    for _, dst_col in metric_cols:
        if dst_col not in wide_df.columns:
            wide_df[dst_col] = np.nan

    return wide_df


# ═══════════════════════════════════════════════════════════════════════════════
# SECTOR MAPPING — all 92 companies manually classified
# ═══════════════════════════════════════════════════════════════════════════════
SECTOR_MAP = {
    # IT & Technology
    "TCS":        ("IT", "IT Services"),
    "INFY":       ("IT", "IT Services"),
    "HCLTECH":    ("IT", "IT Services"),
    "WIPRO":      ("IT", "IT Services"),
    "TECHM":      ("IT", "IT Services"),
    "LTIM":       ("IT", "IT Services"),
    "NAUKRI":     ("IT", "Internet & Platforms"),
    "BHARTIARTL":  ("Telecom", "Wireless Telecom"),
    # Banking
    "HDFCBANK":   ("Banking", "Private Bank"),
    "ICICIBANK":  ("Banking", "Private Bank"),
    "KOTAKBANK":  ("Banking", "Private Bank"),
    "AXISBANK":   ("Banking", "Private Bank"),
    "INDUSINDBK": ("Banking", "Private Bank"),
    "SBIN":       ("Banking", "Public Bank"),
    "BANKBARODA": ("Banking", "Public Bank"),
    "PNB":        ("Banking", "Public Bank"),
    "CANBK":      ("Banking", "Public Bank"),
    # NBFC & Finance
    "BAJFINANCE": ("NBFC", "Consumer Finance"),
    "BAJAJFINSV": ("NBFC", "Financial Services"),
    "CHOLAFIN":   ("NBFC", "Vehicle Finance"),
    "SHRIRAMFIN": ("NBFC", "Vehicle Finance"),
    "JIOFIN":     ("NBFC", "Financial Services"),
    "PFC":        ("NBFC", "Power Finance"),
    "RECLTD":     ("NBFC", "Power Finance"),
    "IRFC":       ("NBFC", "Infra Finance"),
    "BAJAJHLDNG": ("NBFC", "Holding Company"),
    # Insurance
    "HDFCLIFE":   ("Insurance", "Life Insurance"),
    "SBILIFE":    ("Insurance", "Life Insurance"),
    "LICI":       ("Insurance", "Life Insurance"),
    "ICICIPRULI": ("Insurance", "Life Insurance"),
    "ICICIGI":    ("Insurance", "General Insurance"),
    # Energy & Oil
    "RELIANCE":   ("Energy", "Diversified Energy"),
    "ONGC":       ("Energy", "Upstream Oil & Gas"),
    "BPCL":       ("Energy", "Downstream Oil & Gas"),
    "IOC":        ("Energy", "Downstream Oil & Gas"),
    "GAIL":       ("Energy", "Gas Distribution"),
    "ATGL":       ("Energy", "Gas Distribution"),
    # Power & Renewables
    "NTPC":       ("Power", "Power Generation"),
    "ADANIPOWER": ("Power", "Power Generation"),
    "ADANIGREEN": ("Power", "Renewable Energy"),
    "ADANIENSOL": ("Power", "Renewable Energy"),
    "TATAPOWER":  ("Power", "Power Generation"),
    "JSWENERGY":  ("Power", "Power Generation"),
    "NHPC":       ("Power", "Hydropower"),
    "POWERGRID":  ("Power", "Power Transmission"),
    "COALINDIA":  ("Power", "Coal Mining"),
    # Infrastructure & Conglomerates
    "ADANIENT":   ("Infrastructure", "Conglomerate"),
    "ADANIPORTS": ("Infrastructure", "Ports & Logistics"),
    "LT":         ("Infrastructure", "Engineering & Construction"),
    "SIEMENS":    ("Infrastructure", "Industrial Equipment"),
    "ABB":        ("Infrastructure", "Industrial Equipment"),
    "BEL":        ("Infrastructure", "Defence Electronics"),
    "HAL":        ("Infrastructure", "Defence Aerospace"),
    "BHEL":       ("Infrastructure", "Heavy Engineering"),
    # Cement
    "AMBUJACEM":  ("Cement", "Cement"),
    "SHREECEM":   ("Cement", "Cement"),
    "GRASIM":     ("Cement", "Diversified Materials"),
    # Metals & Mining
    "TATASTEEL":  ("Metals", "Steel"),
    "JSWSTEEL":   ("Metals", "Steel"),
    "JINDALSTEL": ("Metals", "Steel"),
    "HINDALCO":   ("Metals", "Aluminium"),
    # Auto
    "MARUTI":     ("Auto", "Passenger Vehicles"),
    "TATAMOTORS": ("Auto", "Diversified Auto"),
    "M&M":        ("Auto", "Utility Vehicles"),
    "BAJAJ-AUTO": ("Auto", "Two Wheelers"),
    "HEROMOTOCO": ("Auto", "Two Wheelers"),
    "EICHERMOT":  ("Auto", "Two Wheelers"),
    "TVSMOTOR":   ("Auto", "Two Wheelers"),
    "MOTHERSON":  ("Auto", "Auto Ancillary"),
    # Pharma & Healthcare
    "SUNPHARMA":  ("Pharma", "Diversified Pharma"),
    "DRREDDY":    ("Pharma", "Diversified Pharma"),
    "CIPLA":      ("Pharma", "Diversified Pharma"),
    "DIVISLAB":   ("Pharma", "API & CRAMS"),
    "TORNTPHARM": ("Pharma", "Branded Generics"),
    "APOLLOHOSP": ("Healthcare", "Hospital"),
    # FMCG & Consumer
    "HINDUNILVR": ("FMCG", "Diversified FMCG"),
    "ITC":        ("FMCG", "Diversified FMCG"),
    "NESTLEIND":  ("FMCG", "Food & Beverages"),
    "BRITANNIA":  ("FMCG", "Food & Beverages"),
    "DABUR":      ("FMCG", "Health & Beauty"),
    "GODREJCP":   ("FMCG", "Personal Care"),
    "TATACONSUM": ("FMCG", "Food & Beverages"),
    "PIDILITIND": ("FMCG", "Specialty Chemicals"),
    # Paints & Chemicals
    "ASIANPAINT": ("Paints", "Decorative Paints"),
    # Real Estate
    "DLF":        ("Real Estate", "Residential"),
    "LODHA":      ("Real Estate", "Residential"),
    # Retail & Lifestyle
    "DMART":      ("Retail", "Hypermarket"),
    "TRENT":      ("Retail", "Fashion Retail"),
    "TITAN":      ("Retail", "Jewellery & Watches"),
    # Auto Ancillary / Specialty
    "BOSCHLTD":   ("Auto", "Auto Ancillary"),
    "HAVELLS":    ("Consumer Electronics", "Electrical Equipment"),
    # Travel & Logistics
    "INDIGO":     ("Aviation", "Passenger Airlines"),
    "IRCTC":      ("Travel", "Rail Ticketing & Catering"),
}


def build_sector_mapping() -> pd.DataFrame:
    rows = [
        {"company_id": k, "sector": v[0], "sub_sector": v[1]}
        for k, v in SECTOR_MAP.items()
    ]
    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════════════════════
# NUMERIC CLEANING HELPERS
# ═══════════════════════════════════════════════════════════════════════════════
def to_float(series: pd.Series) -> pd.Series:
    """Convert a string series to float, replacing nulls with NaN."""
    return pd.to_numeric(
        series.replace(list(NULL_VALUES), np.nan),
        errors="coerce"
    )


def clean_nulls(df: pd.DataFrame) -> pd.DataFrame:
    return df.replace(list(NULL_VALUES), np.nan)


# ═══════════════════════════════════════════════════════════════════════════════
# TABLE-SPECIFIC CLEANERS
# ═══════════════════════════════════════════════════════════════════════════════
def clean_companies(df: pd.DataFrame) -> pd.DataFrame:
    df = clean_nulls(df)
    df.rename(columns={"id": "company_id"}, inplace=True)
    df["company_name"]    = df["company_name"].str.strip()
    df["face_value"]      = to_float(df["face_value"])
    df["book_value"]      = to_float(df["book_value"])
    df["roce_percentage"] = to_float(df["roce_percentage"])
    df["roe_percentage"]  = to_float(df["roe_percentage"])
    # Attach sector info
    sector_df = build_sector_mapping()
    df = df.merge(sector_df, on="company_id", how="left")
    return df


def clean_analysis(df: pd.DataFrame) -> pd.DataFrame:
    df = clean_nulls(df)
    return expand_analysis(df)


def clean_financials(df: pd.DataFrame, numeric_cols: list) -> pd.DataFrame:
    df = clean_nulls(df)
    df.rename(columns={"company_id": "company_id"}, inplace=True)
    df = apply_year_columns(df, col="year")
    for col in numeric_cols:
        if col in df.columns:
            df[col] = to_float(df[col])
    return df


def clean_balancesheet(df: pd.DataFrame) -> pd.DataFrame:
    numeric = [
        "equity_capital", "reserves", "borrowings", "other_liabilities",
        "total_liabilities", "fixed_assets", "cwip", "investments",
        "other_asset", "total_assets",
    ]
    df = clean_financials(df, numeric)
    df.rename(columns={"other_asset": "other_assets"}, inplace=True)

    # Computed columns
    total_equity = df["equity_capital"] + df["reserves"]
    df["debt_to_equity"]  = df["borrowings"] / total_equity.replace(0, np.nan)
    df["equity_ratio"]    = total_equity / df["total_assets"].replace(0, np.nan)
    df["total_equity"]    = total_equity
    return df


def clean_profitandloss(df: pd.DataFrame) -> pd.DataFrame:
    numeric = [
        "sales", "expenses", "operating_profit", "opm_percentage",
        "other_income", "interest", "depreciation", "profit_before_tax",
        "tax_percentage", "net_profit", "eps", "dividend_payout",
    ]
    df = clean_financials(df, numeric)
    df.rename(columns={
        "opm_percentage":  "opm_pct",
        "tax_percentage":  "tax_pct",
        "dividend_payout": "dividend_payout_pct",
    }, inplace=True)

    # Computed columns
    df["net_profit_margin_pct"] = (
        df["net_profit"] / df["sales"].replace(0, np.nan) * 100
    )
    df["expense_ratio_pct"] = (
        df["expenses"] / df["sales"].replace(0, np.nan) * 100
    )
    df["interest_coverage"] = (
        df["operating_profit"] / df["interest"].replace(0, np.nan)
    )
    return df


def clean_cashflow(df: pd.DataFrame) -> pd.DataFrame:
    numeric = [
        "operating_activity", "investing_activity",
        "financing_activity", "net_cash_flow",
    ]
    df = clean_financials(df, numeric)
    df["free_cash_flow"] = df["operating_activity"] + df["investing_activity"]
    return df


def clean_prosandcons(df: pd.DataFrame) -> pd.DataFrame:
    df = clean_nulls(df)
    df["pros"] = df["pros"].str.strip()
    df["cons"] = df["cons"].str.strip()
    return df


def clean_documents(df: pd.DataFrame) -> pd.DataFrame:
    df = clean_nulls(df)
    df["Year"] = to_float(df["Year"]).astype("Int64")
    df.rename(columns={"Year": "year", "Annual_Report": "annual_report_url"}, inplace=True)
    return df


# ═══════════════════════════════════════════════════════════════════════════════
# CROSS-TABLE COMPUTED COLUMNS (require join)
# ═══════════════════════════════════════════════════════════════════════════════
def compute_cross_table_metrics(
    pl: pd.DataFrame,
    bs: pd.DataFrame,
    cf: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Compute asset_turnover, return_on_assets (join P&L + B/S)
    Compute cash_conversion_ratio (join CF + P&L)
    Updates P&L and CF dataframes in-place, returns them.
    """
    join_keys = ["company_id", "year_label"]

    # asset_turnover & ROA: P&L ← join ← B/S
    bs_sub = bs[join_keys + ["total_assets"]].copy()
    pl = pl.merge(bs_sub, on=join_keys, how="left", suffixes=("", "_bs"))
    pl["asset_turnover"] = pl["sales"] / pl["total_assets"].replace(0, np.nan)
    pl["return_on_assets"] = (
        pl["net_profit"] / pl["total_assets"].replace(0, np.nan) * 100
    )

    # cash_conversion_ratio: CF ← join ← P&L
    pl_sub = pl[join_keys + ["net_profit"]].copy()
    cf = cf.merge(pl_sub, on=join_keys, how="left", suffixes=("", "_pl"))
    cf["cash_conversion_ratio"] = (
        cf["operating_activity"] / cf["net_profit"].replace(0, np.nan)
    )

    return pl, cf


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════
def main():
    print("=" * 60)
    print("ETL 02 — Clean & Transform")
    print("=" * 60)

    # ── 1. Companies ──────────────────────────────────────────────────────────
    print("\n[companies]")
    df = pd.read_csv(RAW_CSV / "companies.csv", dtype=str)
    df = clean_companies(df)
    out = CLEAN_CSV / "companies.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"  ✓ {len(df)} rows → {out.name}")

    # ── 2. Analysis ───────────────────────────────────────────────────────────
    print("\n[analysis]")
    df = pd.read_csv(RAW_CSV / "analysis.csv", dtype=str)
    df = clean_analysis(df)
    out = CLEAN_CSV / "analysis.csv"
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"  ✓ {len(df)} rows (expanded tidy) → {out.name}")

    # ── 3. Balance Sheet ──────────────────────────────────────────────────────
    print("\n[balancesheet]")
    df_bs = pd.read_csv(RAW_CSV / "balancesheet.csv", dtype=str)
    df_bs = clean_balancesheet(df_bs)
    out = CLEAN_CSV / "balancesheet.csv"
    df_bs.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"  ✓ {len(df_bs)} rows → {out.name}")

    # ── 4. Profit & Loss ──────────────────────────────────────────────────────
    print("\n[profitandloss]")
    df_pl = pd.read_csv(RAW_CSV / "profitandloss.csv", dtype=str)
    df_pl = clean_profitandloss(df_pl)
    out = CLEAN_CSV / "profitandloss.csv"
    df_pl.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"  ✓ {len(df_pl)} rows → {out.name}")

    # ── 5. Cash Flow ──────────────────────────────────────────────────────────
    print("\n[cashflow]")
    df_cf = pd.read_csv(RAW_CSV / "cashflow.csv", dtype=str)
    df_cf = clean_cashflow(df_cf)
    out = CLEAN_CSV / "cashflow.csv"
    df_cf.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"  ✓ {len(df_cf)} rows → {out.name}")

    # ── 6. Cross-table computed columns ───────────────────────────────────────
    print("\n[cross-table metrics]")
    df_pl, df_cf = compute_cross_table_metrics(df_pl, df_bs, df_cf)
    df_pl.to_csv(CLEAN_CSV / "profitandloss.csv", index=False, encoding="utf-8-sig")
    df_cf.to_csv(CLEAN_CSV / "cashflow.csv",      index=False, encoding="utf-8-sig")
    print("  ✓ asset_turnover, return_on_assets added to profitandloss")
    print("  ✓ cash_conversion_ratio added to cashflow")

    # ── 7. Pros & Cons ────────────────────────────────────────────────────────
    print("\n[prosandcons]")
    df = pd.read_csv(RAW_CSV / "prosandcons.csv", dtype=str)
    df = clean_prosandcons(df)
    df.to_csv(CLEAN_CSV / "prosandcons.csv", index=False, encoding="utf-8-sig")
    print(f"  ✓ {len(df)} rows → prosandcons.csv")

    # ── 8. Documents ──────────────────────────────────────────────────────────
    print("\n[documents]")
    df = pd.read_csv(RAW_CSV / "documents.csv", dtype=str)
    df = clean_documents(df)
    df.to_csv(CLEAN_CSV / "documents.csv", index=False, encoding="utf-8-sig")
    print(f"  ✓ {len(df)} rows → documents.csv")

    # ── 9. Sector mapping ─────────────────────────────────────────────────────
    print("\n[sector_mapping]")
    sector_df = build_sector_mapping()
    sector_path = ROOT / "data" / "sector_mapping.csv"
    sector_df.to_csv(sector_path, index=False, encoding="utf-8-sig")
    print(f"  ✓ {len(sector_df)} companies mapped → sector_mapping.csv")

    print("\n" + "=" * 60)
    print("✅ ETL 02 complete. Run etl/03_load_to_warehouse.py next.")
    print("=" * 60)


if __name__ == "__main__":
    main()
