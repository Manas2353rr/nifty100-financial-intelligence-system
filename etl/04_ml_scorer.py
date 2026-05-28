"""
ETL Script 04 — ML Company Health Scorer
==========================================
Computes a composite 0-100 health score for each Nifty 100 company
across 7 financial dimensions, then assigns a health label.

Score Dimensions (weights sum to 1.0):
  ┌──────────────────────┬────────┬──────────────────────────────────────────┐
  │ Dimension            │ Weight │ Key Metrics                              │
  ├──────────────────────┼────────┼──────────────────────────────────────────┤
  │ Profitability        │  0.25  │ Net margin, ROA, OPM, ROE                │
  │ Growth               │  0.20  │ Sales CAGR, Profit CAGR, EPS growth      │
  │ Leverage             │  0.15  │ Debt/Equity, Interest Coverage           │
  │ Cash Flow Quality    │  0.20  │ FCF, Cash Conversion Ratio, OCF trend    │
  │ Dividend             │  0.05  │ Dividend payout consistency              │
  │ Earnings Trend       │  0.10  │ 3Y net profit slope (linear regression)  │
  │ Efficiency           │  0.05  │ Asset turnover, Expense ratio            │
  └──────────────────────┴────────┴──────────────────────────────────────────┘

Scoring method:
  Each metric is ranked percentile-wise across all companies in the
  universe (0th percentile = worst = 0, 100th = best = 100). Outlier
  clipping at 1st/99th percentile prevents a single extreme company
  from distorting the scale. Sub-scores are then combined using the
  weights above.

Health Labels:
  80-100  EXCELLENT  (#1DB954 green)
  60-80   GOOD       (#2ECC71 light green)
  40-60   AVERAGE    (#F39C12 amber)
  20-40   WEAK       (#E74C3C red)
  0-20    POOR       (#922B21 dark red)

Outputs:
  • data/clean/ml_scores.csv         — scores for all companies
  • data/clean/ml_scores_detail.csv  — per-dimension breakdown
  • Writes to fact_ml_scores in PostgreSQL (if DB available)

Usage:
    python etl/04_ml_scorer.py [--no-db]
"""

import sys
import warnings
import argparse
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime
from scipy import stats

warnings.filterwarnings("ignore", category=RuntimeWarning)

# ── Paths ─────────────────────────────────────────────────────────────────────
ROOT      = Path(__file__).resolve().parent.parent
CLEAN_CSV = ROOT / "data" / "clean"

# ── Score weights ─────────────────────────────────────────────────────────────
WEIGHTS = {
    "profitability": 0.25,
    "growth":        0.20,
    "leverage":      0.15,
    "cashflow":      0.20,
    "dividend":      0.05,
    "trend":         0.10,
    "efficiency":    0.05,
}

# ── Health label bands ────────────────────────────────────────────────────────
HEALTH_LABELS = [
    (80, 100, "EXCELLENT"),
    (60,  80, "GOOD"),
    (40,  60, "AVERAGE"),
    (20,  40, "WEAK"),
    (0,   20, "POOR"),
]


# ═══════════════════════════════════════════════════════════════════════════════
# DATA LOADING
# ═══════════════════════════════════════════════════════════════════════════════

def load_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Load and prep the four clean tables needed for scoring."""
    pl = pd.read_csv(CLEAN_CSV / "profitandloss.csv")
    bs = pd.read_csv(CLEAN_CSV / "balancesheet.csv")
    cf = pd.read_csv(CLEAN_CSV / "cashflow.csv")
    an = pd.read_csv(CLEAN_CSV / "analysis.csv")

    # Rename company_id → symbol for consistency
    for df in [pl, bs, cf]:
        if "company_id" in df.columns:
            df.rename(columns={"company_id": "symbol"}, inplace=True)
    if "company_id" in an.columns:
        an.rename(columns={"company_id": "symbol"}, inplace=True)

    # Numeric coercion
    num_pl = ["sales","net_profit","operating_profit","opm_pct","interest",
              "eps","dividend_payout_pct","net_profit_margin_pct",
              "interest_coverage","asset_turnover","return_on_assets",
              "expense_ratio_pct"]
    num_bs = ["equity_capital","reserves","borrowings","total_assets",
              "debt_to_equity","equity_ratio","total_equity"]
    num_cf = ["operating_activity","investing_activity","net_cash_flow",
              "free_cash_flow","cash_conversion_ratio"]
    num_an = ["compounded_sales_growth_pct","compounded_profit_growth_pct",
              "stock_price_cagr_pct","roe_pct"]

    for df, cols in [(pl,num_pl),(bs,num_bs),(cf,num_cf),(an,num_an)]:
        for c in cols:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors="coerce")

    # sort_order for time-series work
    for df in [pl, bs, cf]:
        if "sort_order" in df.columns:
            df["sort_order"] = pd.to_numeric(df["sort_order"], errors="coerce")

    return pl, bs, cf, an


# ═══════════════════════════════════════════════════════════════════════════════
# FEATURE EXTRACTION — latest 3 years per company
# ═══════════════════════════════════════════════════════════════════════════════

def latest_years(df: pd.DataFrame, n: int = 3, exclude_ttm: bool = True) -> pd.DataFrame:
    """Return last n non-TTM fiscal years per company, sorted ascending."""
    d = df.copy()
    if exclude_ttm and "is_ttm" in d.columns:
        d = d[d["is_ttm"].astype(str).str.lower() != "true"]
    elif exclude_ttm and "year_label" in d.columns:
        d = d[d["year_label"] != "TTM"]
    d = d.sort_values(["symbol", "sort_order"], ascending=True)
    return d.groupby("symbol").tail(n)


def agg_latest(df: pd.DataFrame, col: str, n: int = 3,
               agg: str = "median") -> pd.Series:
    """Aggregate `col` over last n years, returns Series indexed by symbol."""
    sub = latest_years(df, n=n)
    if agg == "median":
        return sub.groupby("symbol")[col].median()
    elif agg == "mean":
        return sub.groupby("symbol")[col].mean()
    elif agg == "last":
        return sub.sort_values("sort_order").groupby("symbol")[col].last()
    elif agg == "sum":
        return sub.groupby("symbol")[col].sum()


# ═══════════════════════════════════════════════════════════════════════════════
# PERCENTILE SCORING ENGINE
# ═══════════════════════════════════════════════════════════════════════════════

def percentile_score(series: pd.Series, higher_is_better: bool = True,
                     clip_pct: float = 1.0) -> pd.Series:
    """
    Convert a raw metric series to a 0-100 percentile score across the universe.
    Clips outliers at clip_pct / (100 - clip_pct) before ranking.
    NaN companies receive the universe median score (50).
    """
    s = series.copy().astype(float)
    lo = np.nanpercentile(s, clip_pct)
    hi = np.nanpercentile(s, 100 - clip_pct)
    s  = s.clip(lo, hi)

    # Rank: pct=True gives 0.0-1.0 fractional rank
    ranks = s.rank(pct=True, na_option="keep") * 100

    if not higher_is_better:
        ranks = 100 - ranks

    # Fill NaN with neutral 50
    ranks = ranks.fillna(50.0)
    return ranks.clip(0, 100)


def combine_scores(score_dict: dict, weights: dict) -> pd.Series:
    """Weighted average of multiple score series, all indexed by symbol."""
    total_weight = sum(weights[k] for k in score_dict)
    combined = None
    for key, scores in score_dict.items():
        w = weights[key] / total_weight   # re-normalize in case partial
        if combined is None:
            combined = scores * w
        else:
            combined = combined.add(scores * w, fill_value=0)
    return combined.clip(0, 100)


# ═══════════════════════════════════════════════════════════════════════════════
# DIMENSION SCORERS
# ═══════════════════════════════════════════════════════════════════════════════

def score_profitability(pl: pd.DataFrame, bs: pd.DataFrame) -> pd.Series:
    """
    Combines: net_profit_margin, return_on_assets, opm_pct, roe (from B/S).
    Uses median of last 3 years to smooth one-off hits.
    """
    npm  = percentile_score(agg_latest(pl, "net_profit_margin_pct"))
    roa  = percentile_score(agg_latest(pl, "return_on_assets"))
    opm  = percentile_score(agg_latest(pl, "opm_pct"))

    # ROE from B/S equity ratio proxy (higher equity_ratio at stable profits ≈ lower leverage ROE boost)
    # We use return_on_assets as ROE proxy when roe not in B/S directly
    raw = pd.concat([npm, roa, opm], axis=1)
    raw.columns = ["npm","roa","opm"]
    return raw.mean(axis=1)


def score_growth(pl: pd.DataFrame, an: pd.DataFrame) -> pd.Series:
    """
    Uses analysis table (CAGR strings already parsed) for 3Y/5Y/10Y.
    Falls back to computed EPS growth from P&L for companies missing analysis data.
    """
    # From analysis table — prefer 3Y CAGR, fall back to 5Y
    an_3y  = an[an["period"] == "3Y"].set_index("symbol")
    an_5y  = an[an["period"] == "5Y"].set_index("symbol")
    an_10y = an[an["period"] == "10Y"].set_index("symbol")

    sales_growth  = an_3y["compounded_sales_growth_pct"].combine_first(
                    an_5y["compounded_sales_growth_pct"]).combine_first(
                    an_10y["compounded_sales_growth_pct"])
    profit_growth = an_3y["compounded_profit_growth_pct"].combine_first(
                    an_5y["compounded_profit_growth_pct"]).combine_first(
                    an_10y["compounded_profit_growth_pct"])

    # Fallback: compute EPS YoY growth from P&L for missing symbols
    eps_data = latest_years(pl, n=5)
    eps_cagr = eps_data.groupby("symbol").apply(_eps_cagr).rename("eps_cagr")

    all_syms = pl["symbol"].unique()
    idx = pd.Index(all_syms)

    sg = sales_growth.reindex(idx)
    pg = profit_growth.reindex(idx)
    eg = eps_cagr.reindex(idx)

    # Fill missing growth with EPS CAGR
    sg = sg.fillna(eg)
    pg = pg.fillna(eg)

    sg_score = percentile_score(sg)
    pg_score = percentile_score(pg)
    eg_score = percentile_score(eg)

    return (sg_score * 0.4 + pg_score * 0.4 + eg_score * 0.2)


def _eps_cagr(group: pd.DataFrame) -> float:
    """Compute EPS CAGR over available years using log-linear regression."""
    g = group.dropna(subset=["eps"]).sort_values("sort_order")
    if len(g) < 2:
        return np.nan
    eps = g["eps"].values.astype(float)
    eps = eps[eps > 0]          # log requires positive values
    if len(eps) < 2:
        return np.nan
    n = len(eps)
    cagr = (eps[-1] / eps[0]) ** (1 / (n - 1)) - 1
    return cagr * 100           # return as %


def score_leverage(bs: pd.DataFrame) -> pd.Series:
    """
    Lower debt_to_equity = better (for most sectors).
    Higher interest_coverage = better.
    Note: Banks/NBFCs naturally have high D/E — we don't sector-adjust here
    (that would require sector-relative scoring, a v2 enhancement).
    """
    dte = agg_latest(bs, "debt_to_equity")
    eqr = agg_latest(bs, "equity_ratio")

    dte_score = percentile_score(dte, higher_is_better=False)
    eqr_score = percentile_score(eqr, higher_is_better=True)

    return (dte_score * 0.6 + eqr_score * 0.4)


def score_cashflow(cf: pd.DataFrame, pl: pd.DataFrame) -> pd.Series:
    """
    FCF consistency + cash conversion ratio + OCF positivity.
    """
    # FCF: median over last 3 years
    fcf_med   = agg_latest(cf, "free_cash_flow", agg="median")
    fcf_score = percentile_score(fcf_med)

    # Cash conversion ratio: operating_cf / net_profit
    ccr       = agg_latest(cf, "cash_conversion_ratio", agg="median")
    ccr_score = percentile_score(ccr)

    # OCF consistency: count of positive OCF years in last 5Y
    ocf_5y    = latest_years(cf, n=5)
    ocf_pos   = (ocf_5y.groupby("symbol")["operating_activity"]
                 .apply(lambda x: (x > 0).sum() / len(x) * 100))
    ocf_score = percentile_score(ocf_pos)

    return (fcf_score * 0.40 + ccr_score * 0.35 + ocf_score * 0.25)


def score_dividend(pl: pd.DataFrame) -> pd.Series:
    """
    Dividend payout consistency: companies that pay dividends regularly
    score higher. Zero-payout companies (growth cos.) score at median.
    """
    div_5y     = latest_years(pl, n=5)
    # Count years with non-zero dividend
    div_freq   = (div_5y.groupby("symbol")["dividend_payout_pct"]
                  .apply(lambda x: (x.fillna(0) > 0).sum() / len(x) * 100))
    div_avg    = agg_latest(pl, "dividend_payout_pct", agg="median").fillna(0)

    freq_score = percentile_score(div_freq)
    amt_score  = percentile_score(div_avg)

    return (freq_score * 0.5 + amt_score * 0.5)


def score_trend(pl: pd.DataFrame) -> pd.Series:
    """
    Linear regression slope of net_profit over last 5 years, normalised
    by the company's own mean profit (so it's scale-independent).
    Positive slope = improving trend.
    """
    data   = latest_years(pl, n=5)
    slopes = data.groupby("symbol").apply(_profit_trend_slope)
    return percentile_score(slopes)


def _profit_trend_slope(group: pd.DataFrame) -> float:
    """Returns normalised profit growth slope (% of mean) using linear regression."""
    g = group.dropna(subset=["net_profit","sort_order"]).sort_values("sort_order")
    if len(g) < 3:
        return np.nan
    x   = np.arange(len(g), dtype=float)
    y   = g["net_profit"].values.astype(float)
    mean_y = np.abs(np.mean(y))
    if mean_y == 0:
        return 0.0
    slope, *_ = stats.linregress(x, y)
    return (slope / mean_y) * 100   # slope as % of mean profit per year


def score_efficiency(pl: pd.DataFrame) -> pd.Series:
    """
    Asset turnover (higher = better) and expense ratio (lower = better).
    """
    at_score  = percentile_score(agg_latest(pl, "asset_turnover"))
    exp_score = percentile_score(agg_latest(pl, "expense_ratio_pct"),
                                 higher_is_better=False)
    return (at_score * 0.5 + exp_score * 0.5)


# ═══════════════════════════════════════════════════════════════════════════════
# HEALTH LABEL
# ═══════════════════════════════════════════════════════════════════════════════

def assign_label(score: float) -> str:
    for lo, hi, label in HEALTH_LABELS:
        if lo <= score <= hi:
            return label
    return "POOR"


# ═══════════════════════════════════════════════════════════════════════════════
# DB WRITER
# ═══════════════════════════════════════════════════════════════════════════════

def write_to_db(scores_df: pd.DataFrame, computed_at: datetime):
    """Write scores to fact_ml_scores. Skips gracefully if DB unavailable."""
    try:
        import os, psycopg2, psycopg2.extras
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")

        conn = psycopg2.connect(
            host    = os.getenv("POSTGRES_HOST",     "localhost"),
            port    = os.getenv("POSTGRES_PORT",     "5432"),
            dbname  = os.getenv("POSTGRES_DB",       "nifty100_dw"),
            user    = os.getenv("POSTGRES_USER",     "nifty100"),
            password= os.getenv("POSTGRES_PASSWORD", "nifty100secret"),
        )

        cols = ["symbol","overall_score","profitability_score","growth_score",
                "leverage_score","cashflow_score","dividend_score","trend_score",
                "health_label"]

        rows = [
            [row["symbol"], _round(row["overall_score"]),
             _round(row["profitability"]), _round(row["growth"]),
             _round(row["leverage"]),      _round(row["cashflow"]),
             _round(row["dividend"]),      _round(row["trend"]),
             row["health_label"]]
            for _, row in scores_df.iterrows()
        ]

        sql = """
            INSERT INTO fact_ml_scores
                (symbol, overall_score, profitability_score, growth_score,
                 leverage_score, cashflow_score, dividend_score, trend_score,
                 health_label, computed_at)
            VALUES %s
        """
        vals = [r + [computed_at] for r in rows]

        with conn.cursor() as cur:
            psycopg2.extras.execute_values(cur, sql, vals)
        conn.commit()
        conn.close()
        print(f"  ✓ {len(rows)} score rows written to fact_ml_scores")

    except Exception as e:
        print(f"  ⚠ DB write skipped: {e}")


def _round(val) -> float | None:
    try:
        return round(float(val), 2)
    except (TypeError, ValueError):
        return None


# ═══════════════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════════════

def main(write_db: bool = True):
    print("=" * 60)
    print("ETL 04 — ML Company Health Scorer")
    print("=" * 60)
    t0 = datetime.now()

    # ── Load data ─────────────────────────────────────────────────────────────
    print("\n[1/4] Loading clean data...")
    pl, bs, cf, an = load_data()
    all_symbols = sorted(pl["symbol"].unique())
    print(f"  Companies: {len(all_symbols)}  |  P&L rows: {len(pl)}  |  B/S rows: {len(bs)}  |  CF rows: {len(cf)}")

    # ── Compute sub-scores ────────────────────────────────────────────────────
    print("\n[2/4] Computing dimension scores...")
    idx = pd.Index(all_symbols, name="symbol")

    sub_scores = {}
    dimensions = [
        ("profitability", lambda: score_profitability(pl, bs)),
        ("growth",        lambda: score_growth(pl, an)),
        ("leverage",      lambda: score_leverage(bs)),
        ("cashflow",      lambda: score_cashflow(cf, pl)),
        ("dividend",      lambda: score_dividend(pl)),
        ("trend",         lambda: score_trend(pl)),
        ("efficiency",    lambda: score_efficiency(pl)),
    ]

    for name, fn in dimensions:
        s = fn().reindex(idx).fillna(50.0).clip(0, 100)
        sub_scores[name] = s
        print(f"  ✓ {name:<16}  mean={s.mean():.1f}  min={s.min():.1f}  max={s.max():.1f}")

    # ── Combine into overall score ────────────────────────────────────────────
    print("\n[3/4] Computing overall scores...")
    overall = combine_scores(sub_scores, WEIGHTS).reindex(idx).fillna(50.0)

    # ── Build output DataFrame ────────────────────────────────────────────────
    results = pd.DataFrame({"symbol": all_symbols})
    results = results.set_index("symbol")
    for name, scores in sub_scores.items():
        results[name] = scores
    results["overall_score"] = overall
    results["health_label"]  = results["overall_score"].apply(assign_label)
    results = results.reset_index()

    # ── Save CSVs ─────────────────────────────────────────────────────────────
    out_main   = CLEAN_CSV / "ml_scores.csv"
    out_detail = CLEAN_CSV / "ml_scores_detail.csv"

    summary_cols = ["symbol","overall_score","health_label",
                    "profitability","growth","leverage","cashflow",
                    "dividend","trend","efficiency"]
    results[summary_cols].sort_values("overall_score", ascending=False).to_csv(
        out_main, index=False, float_format="%.2f")

    results.sort_values("overall_score", ascending=False).to_csv(
        out_detail, index=False, float_format="%.2f")

    print(f"  ✓ Saved: {out_main.name}")
    print(f"  ✓ Saved: {out_detail.name}")

    # ── Print leaderboard ─────────────────────────────────────────────────────
    print("\n── Top 15 Companies by Health Score ─────────────────────")
    print(f"  {'Rank':<5} {'Symbol':<14} {'Score':>6}  {'Label':<10}  "
          f"{'Prof':>5}  {'Grow':>5}  {'Levg':>5}  {'CFlow':>5}  {'Trend':>5}")
    print("  " + "-" * 75)
    top = results.sort_values("overall_score", ascending=False).head(15)
    for i, (_, row) in enumerate(top.iterrows(), 1):
        print(f"  {i:<5} {row['symbol']:<14} {row['overall_score']:>6.1f}  "
              f"{row['health_label']:<10}  "
              f"{row['profitability']:>5.1f}  {row['growth']:>5.1f}  "
              f"{row['leverage']:>5.1f}  {row['cashflow']:>5.1f}  {row['trend']:>5.1f}")

    print("\n── Health Label Distribution ────────────────────────────")
    dist = results["health_label"].value_counts()
    for label in ["EXCELLENT","GOOD","AVERAGE","WEAK","POOR"]:
        count = dist.get(label, 0)
        bar   = "█" * int(count * 2)
        print(f"  {label:<10} {count:>3}  {bar}")

    # ── Write to DB ───────────────────────────────────────────────────────────
    if write_db:
        print("\n[4/4] Writing to PostgreSQL...")
        write_to_db(results, t0)
    else:
        print("\n[4/4] Skipping DB write (--no-db flag)")

    elapsed = (datetime.now() - t0).total_seconds()
    print(f"\n✅ ML Scorer complete in {elapsed:.1f}s")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Nifty 100 ML Health Scorer")
    parser.add_argument("--no-db", action="store_true",
                        help="Skip writing to PostgreSQL")
    args = parser.parse_args()
    main(write_db=not args.no_db)
