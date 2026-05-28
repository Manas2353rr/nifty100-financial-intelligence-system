"""
ETL Script 03 — Load to PostgreSQL Data Warehouse
===================================================
Reads all clean CSVs from data/clean/ and loads them into the PostgreSQL
star schema using upserts (ON CONFLICT DO UPDATE) so this script is
fully idempotent — safe to re-run after every refresh.

Load order:
    1. dim_sector        (no FK deps)
    2. dim_year          (no FK deps)
    3. dim_company       (no FK deps)
    4. fact_profit_loss  (FK → dim_company, dim_year)
    5. fact_balance_sheet
    6. fact_cash_flow
    7. fact_analysis
    8. fact_pros_cons
    9. documents

Usage:
    python etl/03_load_to_warehouse.py

Environment variables (or .env file):
    POSTGRES_HOST     default: localhost
    POSTGRES_PORT     default: 5432
    POSTGRES_DB       default: nifty100_dw
    POSTGRES_USER     default: nifty100
    POSTGRES_PASSWORD default: nifty100secret
"""

import os
import sys
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime

# psycopg2 for direct COPY/upsert; sqlalchemy for pandas to_sql
try:
    import psycopg2
    import psycopg2.extras
    from sqlalchemy import create_engine, text
except ImportError:
    print("ERROR: Run  pip install psycopg2-binary sqlalchemy  first.")
    sys.exit(1)

# ── dotenv (optional) ────────────────────────────────────────────────────────
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:
    pass

# ── Config ───────────────────────────────────────────────────────────────────
ROOT      = Path(__file__).resolve().parent.parent
CLEAN_CSV = ROOT / "data" / "clean"

DB_HOST   = os.getenv("POSTGRES_HOST",     "localhost")
DB_PORT   = os.getenv("POSTGRES_PORT",     "5432")
DB_NAME   = os.getenv("POSTGRES_DB",       "nifty100_dw")
DB_USER   = os.getenv("POSTGRES_USER",     "nifty100")
DB_PASS   = os.getenv("POSTGRES_PASSWORD", "nifty100secret")

DSN = f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

# ── Helpers ───────────────────────────────────────────────────────────────────
def get_engine():
    engine = create_engine(DSN, pool_pre_ping=True)
    return engine


def get_conn():
    return psycopg2.connect(
        host=DB_HOST, port=DB_PORT, dbname=DB_NAME,
        user=DB_USER, password=DB_PASS,
    )


def nan_to_none(val):
    """Convert NaN/NaT to None for psycopg2."""
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    return val


def df_to_records(df: pd.DataFrame) -> list[dict]:
    """Convert DataFrame to list of dicts with NaN→None."""
    records = df.to_dict(orient="records")
    return [
        {k: nan_to_none(v) for k, v in row.items()}
        for row in records
    ]


def upsert(conn, table: str, records: list[dict], conflict_cols: list[str], update_cols: list[str]):
    """Generic upsert using psycopg2 execute_values."""
    if not records:
        return 0
    cols       = list(records[0].keys())
    values     = [[r[c] for c in cols] for r in records]
    col_str    = ", ".join(f'"{c}"' for c in cols)
    placeholder= ", ".join(["%s"] * len(cols))
    conflict   = ", ".join(f'"{c}"' for c in conflict_cols)
    updates    = ", ".join(f'"{c}" = EXCLUDED."{c}"' for c in update_cols)

    sql = f"""
        INSERT INTO {table} ({col_str})
        VALUES %s
        ON CONFLICT ({conflict}) DO UPDATE SET {updates}, updated_at = NOW()
    """ if "updated_at" in (update_cols + conflict_cols) else f"""
        INSERT INTO {table} ({col_str})
        VALUES %s
        ON CONFLICT ({conflict}) DO UPDATE SET {updates}
    """

    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, values, page_size=500)
    conn.commit()
    return len(records)


def load_csv(stem: str) -> pd.DataFrame:
    path = CLEAN_CSV / f"{stem}.csv"
    if not path.exists():
        raise FileNotFoundError(f"Clean CSV not found: {path}. Run ETL 02 first.")
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""])


def report(table: str, n: int, t0: datetime):
    elapsed = (datetime.now() - t0).total_seconds()
    print(f"  ✓ {table:<25} {n:>6,} rows  ({elapsed:.1f}s)")


# ═══════════════════════════════════════════════════════════════════════════════
# LOADERS — one function per dimension/fact table
# ═══════════════════════════════════════════════════════════════════════════════

def load_dim_sector(conn) -> dict:
    """Returns {sector_name: sector_id} mapping."""
    t0 = datetime.now()
    df = load_csv("companies")
    sectors = (
        df[["sector"]].dropna(subset=["sector"])
        .drop_duplicates()
        .rename(columns={"sector": "sector_name"})
    )
    records = df_to_records(sectors)
    sql = """
        INSERT INTO dim_sector (sector_name)
        VALUES %s
        ON CONFLICT (sector_name) DO NOTHING
    """
    values = [[r["sector_name"]] for r in records]
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, values)
    conn.commit()

    # Return mapping
    with conn.cursor() as cur:
        cur.execute("SELECT sector_name, sector_id FROM dim_sector")
        mapping = {row[0]: row[1] for row in cur.fetchall()}

    report("dim_sector", len(records), t0)
    return mapping


def load_dim_year(conn) -> dict:
    """
    Collects all unique year_labels from the three fact CSVs,
    inserts into dim_year, returns {year_label: year_id}.
    """
    t0 = datetime.now()
    all_years = {}

    for stem in ["balancesheet", "profitandloss", "cashflow"]:
        df = load_csv(stem)
        for _, row in df.iterrows():
            lbl = row.get("year_label")
            if pd.isna(lbl) or str(lbl).strip() == "" or lbl is None:
                continue
            if lbl in all_years:
                continue
            all_years[lbl] = {
                "year_label":  lbl,
                "fiscal_year": _safe_int(row.get("fiscal_year")),
                "month":       row.get("month") if not _is_null(row.get("month")) else None,
                "is_ttm":      str(row.get("is_ttm", "False")).lower() == "true",
                "is_partial":  str(row.get("is_partial", "False")).lower() == "true",
                "sort_order":  _safe_int(row.get("sort_order")) or 0,
            }

    records = list(all_years.values())
    # Deduplicate by year_label (conflict key)
    seen_labels = {}
    for r in records:
        seen_labels[r["year_label"]] = r
    records = list(seen_labels.values())
    sql = """
        INSERT INTO dim_year (year_label, fiscal_year, month, is_ttm, is_partial, sort_order)
        VALUES %s
        ON CONFLICT (year_label) DO NOTHING
    """
    values = [
        [r["year_label"], r["fiscal_year"], r["month"],
         r["is_ttm"], r["is_partial"], r["sort_order"]]
        for r in records
    ]
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, values)
    conn.commit()

    with conn.cursor() as cur:
        cur.execute("SELECT year_label, year_id FROM dim_year")
        mapping = {row[0]: row[1] for row in cur.fetchall()}

    report("dim_year", len(records), t0)
    return mapping


def load_dim_company(conn):
    t0 = datetime.now()
    df = load_csv("companies")

    col_map = {
        "company_id":      "symbol",      # clean CSV uses company_id (ETL02 renamed from id)
        "id":              "symbol",      # fallback for raw CSV
        "company_logo":    "company_logo",
        "company_name":    "company_name",
        "chart_link":      "chart_link",
        "about_company":   "about_company",
        "website":         "website",
        "nse_profile":     "nse_url",
        "bse_profile":     "bse_url",
        "face_value":      "face_value",
        "book_value":      "book_value",
        "roce_percentage": "roce_pct",
        "roe_percentage":  "roe_pct",
        "sector":          "sector",
        "sub_sector":      "sub_sector",
    }
    df = df.rename(columns={k: v for k, v in col_map.items() if k in df.columns})

    insert_cols = [
        "symbol", "company_name", "sector", "sub_sector", "company_logo",
        "website", "chart_link", "nse_url", "bse_url",
        "face_value", "book_value", "roce_pct", "roe_pct", "about_company",
    ]
    for c in insert_cols:
        if c not in df.columns:
            df[c] = None

    records = df_to_records(df[insert_cols])
    update_cols = [c for c in insert_cols if c != "symbol"]

    sql = f"""
        INSERT INTO dim_company ({', '.join(f'"{c}"' for c in insert_cols)})
        VALUES %s
        ON CONFLICT (symbol) DO UPDATE SET
            {', '.join(f'"{c}" = EXCLUDED."{c}"' for c in update_cols)},
            updated_at = NOW()
    """
    values = [[_cast(r[c]) for c in insert_cols] for r in records]
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, values)
    conn.commit()
    report("dim_company", len(records), t0)


def load_fact_profit_loss(conn, year_map: dict):
    t0 = datetime.now()
    df = load_csv("profitandloss")
    num_cols = [
        "sales", "expenses", "operating_profit", "opm_pct", "other_income",
        "interest", "depreciation", "profit_before_tax", "tax_pct",
        "net_profit", "eps", "dividend_payout_pct",
        "net_profit_margin_pct", "expense_ratio_pct", "interest_coverage",
        "asset_turnover", "return_on_assets",
    ]
    df = _attach_year_id(df, year_map)
    df = _coerce_numerics(df, num_cols)

    insert_cols = ["symbol", "year_id", "year_label"] + num_cols

    # Rename company_id → symbol
    if "company_id" in df.columns:
        df.rename(columns={"company_id": "symbol"}, inplace=True)

    df = df[df["year_id"].notna() & df["symbol"].notna()]
    df = df.drop_duplicates(subset=["symbol","year_id"], keep="last")
    records = df_to_records(df[insert_cols])
    n = _bulk_upsert_fact(conn, "fact_profit_loss", records, ["symbol", "year_id"], num_cols + ["year_label"])
    report("fact_profit_loss", n, t0)


def load_fact_balance_sheet(conn, year_map: dict):
    t0 = datetime.now()
    df = load_csv("balancesheet")
    num_cols = [
        "equity_capital", "reserves", "total_equity", "borrowings",
        "other_liabilities", "total_liabilities", "fixed_assets", "cwip",
        "investments", "other_assets", "total_assets",
        "debt_to_equity", "equity_ratio",
    ]
    df = _attach_year_id(df, year_map)
    df = _coerce_numerics(df, num_cols)

    if "company_id" in df.columns:
        df.rename(columns={"company_id": "symbol"}, inplace=True)

    insert_cols = ["symbol", "year_id", "year_label"] + num_cols
    df = df[df["year_id"].notna() & df["symbol"].notna()]
    df = df.drop_duplicates(subset=["symbol","year_id"], keep="last")
    records = df_to_records(df[insert_cols])
    n = _bulk_upsert_fact(conn, "fact_balance_sheet", records, ["symbol", "year_id"], num_cols + ["year_label"])
    report("fact_balance_sheet", n, t0)


def load_fact_cash_flow(conn, year_map: dict):
    t0 = datetime.now()
    df = load_csv("cashflow")
    num_cols = [
        "operating_activity", "investing_activity", "financing_activity",
        "net_cash_flow", "free_cash_flow", "cash_conversion_ratio",
    ]
    df = _attach_year_id(df, year_map)
    df = _coerce_numerics(df, num_cols)

    if "company_id" in df.columns:
        df.rename(columns={"company_id": "symbol"}, inplace=True)

    insert_cols = ["symbol", "year_id", "year_label"] + num_cols
    df = df[df["year_id"].notna() & df["symbol"].notna()]
    df = df.drop_duplicates(subset=["symbol","year_id"], keep="last")
    records = df_to_records(df[insert_cols])
    n = _bulk_upsert_fact(conn, "fact_cash_flow", records, ["symbol", "year_id"], num_cols + ["year_label"])
    report("fact_cash_flow", n, t0)


def load_fact_analysis(conn):
    t0 = datetime.now()
    df = load_csv("analysis")

    num_cols = [
        "compounded_sales_growth_pct", "compounded_profit_growth_pct",
        "stock_price_cagr_pct", "roe_pct",
    ]
    df = _coerce_numerics(df, num_cols)

    if "company_id" in df.columns:
        df.rename(columns={"company_id": "symbol"}, inplace=True)

    insert_cols = ["symbol", "period_label"] + num_cols
    df.rename(columns={"period": "period_label"}, inplace=True)
    for c in insert_cols:
        if c not in df.columns:
            df[c] = None

    df = df[df["symbol"].notna() & df["period_label"].notna()]
    df = df.drop_duplicates(subset=["symbol","period_label"], keep="last")
    records = df_to_records(df[insert_cols])
    n = _bulk_upsert_fact(conn, "fact_analysis", records, ["symbol", "period_label"], num_cols)
    report("fact_analysis", n, t0)


def load_fact_pros_cons(conn):
    t0 = datetime.now()
    df = load_csv("prosandcons")

    if "company_id" in df.columns:
        df.rename(columns={"company_id": "symbol"}, inplace=True)

    rows = []
    for _, row in df.iterrows():
        sym = row.get("symbol") or row.get("company_id")
        if _is_null(sym):
            continue
        for is_pro, col in [(True, "pros"), (False, "cons")]:
            text_val = row.get(col)
            if _is_null(text_val):
                continue
            rows.append({
                "symbol":       sym,
                "is_pro":       is_pro,
                "insight_text": str(text_val).strip(),
                "source":       "MANUAL",
            })

    if not rows:
        report("fact_pros_cons", 0, t0)
        return

    # Deduplicate
    seen = {}
    for r in rows:
        key = (r["symbol"], r["is_pro"], r["insight_text"][:80])
        seen[key] = r
    rows = list(seen.values())
    sql = """
        INSERT INTO fact_pros_cons (symbol, is_pro, insight_text, source)
        VALUES %s
        ON CONFLICT DO NOTHING
    """
    values = [[r["symbol"], r["is_pro"], r["insight_text"], r["source"]] for r in rows]
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, values)
    conn.commit()
    report("fact_pros_cons", len(rows), t0)


def load_documents(conn):
    t0 = datetime.now()
    df = load_csv("documents")

    if "company_id" in df.columns:
        df.rename(columns={"company_id": "symbol"}, inplace=True)

    df = df[df["symbol"].notna() & df["annual_report_url"].notna()]
    df["report_year"] = pd.to_numeric(df["year"], errors="coerce")
    df = df[df["report_year"].notna()]
    df["report_year"] = df["report_year"].astype(int)

    records = df_to_records(df[["symbol", "report_year", "annual_report_url"]])
    sql = """
        INSERT INTO documents (symbol, report_year, annual_report_url)
        VALUES %s
        ON CONFLICT (symbol, report_year) DO UPDATE SET annual_report_url = EXCLUDED.annual_report_url
    """
    values = [[r["symbol"], r["report_year"], r["annual_report_url"]] for r in records]
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, values)
    conn.commit()
    report("documents", len(records), t0)


# ═══════════════════════════════════════════════════════════════════════════════
# INTERNAL HELPERS
# ═══════════════════════════════════════════════════════════════════════════════
def _is_null(val) -> bool:
    if val is None:
        return True
    try:
        return pd.isna(val)
    except (TypeError, ValueError):
        return False


def _safe_int(val):
    if _is_null(val):
        return None
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return None


def _cast(val):
    if _is_null(val):
        return None
    s = str(val).strip()
    if s == "" or s.lower() in {"nan", "none", "null"}:
        return None
    # Try int, then float, then str
    try:
        f = float(s)
        return int(f) if f == int(f) else f
    except ValueError:
        return s


def _attach_year_id(df: pd.DataFrame, year_map: dict) -> pd.DataFrame:
    df["year_id"] = df["year_label"].map(year_map)
    missing = df[df["year_id"].isna()]["year_label"].dropna().unique()
    if len(missing):
        print(f"    ⚠ {len(missing)} year_labels not in dim_year: {missing[:5]}")
    df["year_id"] = pd.to_numeric(df["year_id"], errors="coerce")
    return df


def _coerce_numerics(df: pd.DataFrame, cols: list) -> pd.DataFrame:
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _bulk_upsert_fact(conn, table: str, records: list[dict], conflict_cols: list, update_cols: list) -> int:
    if not records:
        return 0
    # Deduplicate on conflict columns — keep last occurrence
    seen = {}
    for r in records:
        key = tuple(r.get(c) for c in conflict_cols)
        seen[key] = r
    records = list(seen.values())
    cols    = list(records[0].keys())
    values  = [[r[c] for c in cols] for r in records]
    col_str = ", ".join(f'"{c}"' for c in cols)
    conflict= ", ".join(f'"{c}"' for c in conflict_cols)
    updates = ", ".join(f'"{c}" = EXCLUDED."{c}"' for c in update_cols if c not in conflict_cols)
    sql = f"""
        INSERT INTO {table} ({col_str})
        VALUES %s
        ON CONFLICT ({conflict}) DO UPDATE SET {updates}
    """
    with conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, sql, values, page_size=500)
    conn.commit()
    return len(records)


# ═══════════════════════════════════════════════════════════════════════════════
# DATA QUALITY CHECKS
# ═══════════════════════════════════════════════════════════════════════════════
def run_dq_checks(conn):
    print("\n── Data Quality Checks ──────────────────────────────────")
    checks = [
        ("Companies loaded",
         "SELECT COUNT(*) FROM dim_company",
         lambda n: (n >= 90, f"{n} companies")),

        ("Years loaded",
         "SELECT COUNT(*) FROM dim_year",
         lambda n: (n >= 60, f"{n} periods")),

        ("P&L rows",
         "SELECT COUNT(*) FROM fact_profit_loss",
         lambda n: (n >= 1000, f"{n} rows")),

        ("Balance sheet rows",
         "SELECT COUNT(*) FROM fact_balance_sheet",
         lambda n: (n >= 1000, f"{n} rows")),

        ("Cash flow rows",
         "SELECT COUNT(*) FROM fact_cash_flow",
         lambda n: (n >= 900, f"{n} rows")),

        ("Analysis rows",
         "SELECT COUNT(*) FROM fact_analysis",
         lambda n: (n >= 50, f"{n} rows")),

        ("Orphan P&L rows (no company)",
         "SELECT COUNT(*) FROM fact_profit_loss fpl LEFT JOIN dim_company dc ON fpl.symbol=dc.symbol WHERE dc.symbol IS NULL",
         lambda n: (n == 0, f"{n} orphans")),

        ("Orphan P&L rows (no year)",
         "SELECT COUNT(*) FROM fact_profit_loss fpl LEFT JOIN dim_year dy ON fpl.year_id=dy.year_id WHERE dy.year_id IS NULL",
         lambda n: (n == 0, f"{n} orphans")),

        ("NULL sales in P&L",
         "SELECT COUNT(*) FROM fact_profit_loss WHERE sales IS NULL",
         lambda n: (n < 50, f"{n} null sales rows")),

        ("Negative total_assets",
         "SELECT COUNT(*) FROM fact_balance_sheet WHERE total_assets < 0",
         lambda n: (n == 0, f"{n} negative total_assets rows")),
    ]

    all_passed = True
    with conn.cursor() as cur:
        for label, sql, check_fn in checks:
            cur.execute(sql)
            val = cur.fetchone()[0]
            passed, detail = check_fn(val)
            icon = "✓" if passed else "✗"
            print(f"  {icon} {label:<45} {detail}")
            if not passed:
                all_passed = False

    if all_passed:
        print("\n✅ All data quality checks passed.")
    else:
        print("\n⚠  Some checks failed — review data before using dashboards.")


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════
def main():
    print("=" * 60)
    print("ETL 03 — Load to PostgreSQL Star Schema")
    print(f"        DB: {DB_NAME} @ {DB_HOST}:{DB_PORT}")
    print("=" * 60)

    try:
        conn = get_conn()
        print("✓ Database connection established\n")
    except Exception as e:
        print(f"✗ Cannot connect to PostgreSQL: {e}")
        print(f"  Make sure Docker is running:  docker compose up -d postgres")
        sys.exit(1)

    t_start = datetime.now()

    print("── Dimension Tables ──────────────────────────────────────")
    load_dim_company(conn)       # no FK deps
    sector_map = load_dim_sector(conn)
    year_map   = load_dim_year(conn)

    print("\n── Fact Tables ───────────────────────────────────────────")
    load_fact_profit_loss(conn,   year_map)
    load_fact_balance_sheet(conn, year_map)
    load_fact_cash_flow(conn,     year_map)
    load_fact_analysis(conn)
    load_fact_pros_cons(conn)
    load_documents(conn)

    run_dq_checks(conn)

    elapsed = (datetime.now() - t_start).total_seconds()
    print(f"\n✅ ETL 03 complete in {elapsed:.1f}s")
    conn.close()


if __name__ == "__main__":
    main()