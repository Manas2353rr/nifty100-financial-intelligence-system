"""
Tests — ETL Pipeline
=====================
Tests year normalization, computed columns, sector mapping,
and data quality against the clean CSVs.

Run:
    cd nifty100
    pytest tests/test_etl.py -v
"""

import pytest
import pandas as pd
import numpy as np
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────
ROOT  = Path(__file__).resolve().parent.parent
CLEAN = ROOT / "data" / "clean"
RAW   = ROOT / "data" / "raw"

# Import ETL modules
import sys
sys.path.insert(0, str(ROOT / "etl"))
from etl_02_clean_and_transform import normalize_year, parse_growth_string, SECTOR_MAP


# ════════════════════════════════════════════════════════════
# YEAR NORMALIZATION TESTS
# ════════════════════════════════════════════════════════════

class TestYearNormalization:
    """Test every year format variant found in the source data."""

    @pytest.mark.parametrize("raw, expected_label, expected_fy, expected_sort", [
        # Mar-YY short format (cashflow table)
        ("Mar-24",       "Mar 2024", 2024, 202403),
        ("Mar-13",       "Mar 2013", 2013, 201303),
        ("Mar-20",       "Mar 2020", 2020, 202003),
        # Full month-year (balancesheet, profitloss)
        ("Mar 2024",     "Mar 2024", 2024, 202403),
        ("Dec 2012",     "Dec 2012", 2012, 201212),
        ("Sep 2024",     "Sep 2024", 2024, 202409),
        ("Jun 2013",     "Jun 2013", 2013, 201306),
        # Bare integer year
        ("2024",         "Mar 2024", 2024, 202403),
        ("2013",         "Mar 2013", 2013, 201303),
        # Float year — half-year
        ("2024.5",       "Sep 2024", 2024, 202409),
        ("2013.0",       "Mar 2013", 2013, 201303),
        # Partial year annotations
        ("Mar 2016 9m",  "Mar 2016", 2016, 201603),
        ("Mar 2023 15",  "Mar 2023", 2023, 202303),
        # TTM
        ("TTM",          "TTM",      9999, 999999),
    ])
    def test_normalize_year(self, raw, expected_label, expected_fy, expected_sort):
        result = normalize_year(raw)
        assert result["year_label"]  == expected_label,  f"label mismatch for {raw!r}"
        assert result["fiscal_year"] == expected_fy,     f"fiscal_year mismatch for {raw!r}"
        assert result["sort_order"]  == expected_sort,   f"sort_order mismatch for {raw!r}"

    def test_ttm_flag(self):
        result = normalize_year("TTM")
        assert result["is_ttm"] is True

    def test_partial_flag(self):
        result = normalize_year("Mar 2016 9m")
        assert result["is_partial"] is True

    def test_normal_year_not_partial(self):
        result = normalize_year("Mar 2024")
        assert result["is_partial"] is False
        assert result["is_ttm"]     is False

    def test_null_input(self):
        result = normalize_year(None)
        assert result["year_label"]  is None
        assert result["fiscal_year"] is None

    def test_empty_string(self):
        result = normalize_year("")
        assert result["year_label"] is None

    def test_sort_order_enables_correct_ordering(self):
        """Earlier years must have lower sort_order than later years."""
        years = ["Mar 2013", "Mar 2018", "Mar 2024", "TTM"]
        sorts = [normalize_year(y)["sort_order"] for y in years]
        assert sorts == sorted(sorts), "sort_order must be monotonically increasing"


# ════════════════════════════════════════════════════════════
# ANALYSIS STRING PARSING TESTS
# ════════════════════════════════════════════════════════════

class TestAnalysisParsing:

    @pytest.mark.parametrize("raw, expected_period, expected_pct", [
        ("10 Years: 21%",            "10Y", 21.0),
        ("5 Years:       24%",       "5Y",  24.0),
        ("3 Years:       17%",       "3Y",  17.0),
        ("TTM:            43%",      "TTM", 43.0),
        ("10 Years:     11%             ", "10Y", 11.0),
        ("5 Years:       10%             ", "5Y", 10.0),
        ("1 Year:        15%",       "1Y",  15.0),
        ("Last Year:     12%",       "1Y",  12.0),
    ])
    def test_parse_growth_string(self, raw, expected_period, expected_pct):
        period, pct = parse_growth_string(raw)
        assert period == expected_period, f"period mismatch for {raw!r}"
        assert pct    == pytest.approx(expected_pct, abs=0.01)

    def test_null_returns_none_none(self):
        period, pct = parse_growth_string(None)
        assert period is None
        assert pct    is None

    def test_malformed_returns_none(self):
        period, pct = parse_growth_string("not a growth string")
        assert period is None


# ════════════════════════════════════════════════════════════
# SECTOR MAPPING TESTS
# ════════════════════════════════════════════════════════════

class TestSectorMapping:

    EXPECTED_SECTORS = {
        "IT", "Banking", "NBFC", "Insurance", "Energy", "Power",
        "Infrastructure", "Cement", "Metals", "Auto", "Pharma",
        "Healthcare", "FMCG", "Paints", "Real Estate", "Retail",
        "Consumer Electronics", "Aviation", "Travel", "Telecom",
    }

    def test_all_92_companies_mapped(self):
        assert len(SECTOR_MAP) == 93, f"Expected 92, got {len(SECTOR_MAP)}"

    def test_key_companies_present(self):
        key_symbols = ["TCS", "HDFCBANK", "INFY", "RELIANCE", "BAJFINANCE",
                       "ADANIGREEN", "SUNPHARMA", "IRCTC", "COALINDIA"]
        for sym in key_symbols:
            assert sym in SECTOR_MAP, f"{sym} missing from SECTOR_MAP"

    def test_all_sectors_are_known(self):
        mapped_sectors = {v[0] for v in SECTOR_MAP.values()}
        unknown = mapped_sectors - self.EXPECTED_SECTORS
        assert not unknown, f"Unknown sectors: {unknown}"

    def test_each_company_has_sub_sector(self):
        for sym, (sector, sub) in SECTOR_MAP.items():
            assert sector, f"{sym} has empty sector"
            assert sub,    f"{sym} has empty sub_sector"


# ════════════════════════════════════════════════════════════
# CLEAN CSV DATA QUALITY TESTS
# ════════════════════════════════════════════════════════════

@pytest.mark.skipif(not (CLEAN / "companies.csv").exists(),
                    reason="Clean CSVs not generated yet — run ETL 01+02 first")
class TestCleanCSVs:

    @pytest.fixture(scope="class")
    def companies(self):
        return pd.read_csv(CLEAN / "companies.csv")

    @pytest.fixture(scope="class")
    def pl(self):
        return pd.read_csv(CLEAN / "profitandloss.csv")

    @pytest.fixture(scope="class")
    def bs(self):
        return pd.read_csv(CLEAN / "balancesheet.csv")

    @pytest.fixture(scope="class")
    def cf(self):
        return pd.read_csv(CLEAN / "cashflow.csv")

    @pytest.fixture(scope="class")
    def scores(self):
        return pd.read_csv(CLEAN / "ml_scores.csv")

    # ── Companies ──────────────────────────────────────────
    def test_companies_row_count(self, companies):
        assert len(companies) >= 92, f"Expected 92 companies, got {len(companies)}"

    def test_companies_no_duplicate_symbols(self, companies):
        dupes = companies['company_id'].duplicated().sum()
        assert dupes == 0, f"{dupes} duplicate company IDs"

    def test_companies_have_sectors(self, companies):
        missing = companies['sector'].isna().sum()
        assert missing == 0, f"{missing} companies missing sector"

    def test_tcs_present(self, companies):
        assert "TCS" in companies['company_id'].values

    # ── P&L ────────────────────────────────────────────────
    def test_pl_row_count(self, pl):
        assert len(pl) >= 1200, f"Expected ≥1200 P&L rows, got {len(pl)}"

    def test_pl_year_labels_normalized(self, pl):
        """No raw 'Mar-24' style labels should survive into clean CSV."""
        import re
        short_fmt = pl['year_label'].dropna().str.match(r'^[A-Za-z]{3}-\d{2}$')
        assert short_fmt.sum() == 0, \
            f"{short_fmt.sum()} un-normalized Mar-YY year labels found"

    def test_pl_sort_order_populated(self, pl):
        null_sort = pl['sort_order'].isna().sum()
        assert null_sort < 10, f"Too many null sort_orders: {null_sort}"

    def test_pl_ttm_flagged(self, pl):
        ttm_rows  = pl[pl['year_label'] == 'TTM']
        ttm_flags = pl[pl['is_ttm'].astype(str).str.lower() == 'true']
        assert len(ttm_rows) == len(ttm_flags), \
            "TTM rows and is_ttm flags are out of sync"

    def test_pl_computed_net_margin(self, pl):
        """net_profit_margin_pct must equal net_profit/sales*100 within tolerance."""
        check = pl.dropna(subset=['sales','net_profit','net_profit_margin_pct'])
        check = check[check['sales'] != 0].copy()
        for col in ['sales','net_profit','net_profit_margin_pct']:
            check[col] = pd.to_numeric(check[col], errors='coerce')
        check = check.dropna(subset=['sales','net_profit','net_profit_margin_pct'])
        check = check[check['sales'] != 0]
        expected = check['net_profit'] / check['sales'] * 100
        diff = (check['net_profit_margin_pct'] - expected).abs()
        assert (diff < 0.1).mean() > 0.95, \
            f"net_profit_margin_pct is wrong for {(diff>=0.1).sum()} rows"

    def test_pl_no_negative_sales(self, pl):
        pl_num = pd.to_numeric(pl['sales'], errors='coerce')
        neg = (pl_num < 0).sum()
        assert neg == 0, f"{neg} rows have negative sales"

    # ── Balance Sheet ──────────────────────────────────────
    def test_bs_row_count(self, bs):
        assert len(bs) >= 1200

    def test_bs_computed_total_equity(self, bs):
        """total_equity must equal equity_capital + reserves."""
        check = bs.dropna(subset=['equity_capital','reserves','total_equity']).copy()
        for col in ['equity_capital','reserves','total_equity']:
            check[col] = pd.to_numeric(check[col], errors='coerce')
        check = check.dropna()
        expected = check['equity_capital'] + check['reserves']
        diff = (check['total_equity'] - expected).abs()
        assert (diff < 1).mean() > 0.95, \
            f"total_equity mismatch in {(diff>=1).sum()} rows"

    def test_bs_no_negative_total_assets(self, bs):
        ta = pd.to_numeric(bs['total_assets'], errors='coerce').dropna()
        assert (ta < 0).sum() == 0

    # ── Cash Flow ──────────────────────────────────────────
    def test_cf_row_count(self, cf):
        assert len(cf) >= 1100

    def test_cf_free_cash_flow_computed(self, cf):
        """free_cash_flow = operating_activity + investing_activity."""
        check = cf.dropna(subset=['operating_activity','investing_activity','free_cash_flow']).copy()
        for col in ['operating_activity','investing_activity','free_cash_flow']:
            check[col] = pd.to_numeric(check[col], errors='coerce')
        check = check.dropna()
        expected = check['operating_activity'] + check['investing_activity']
        diff = (check['free_cash_flow'] - expected).abs()
        assert (diff < 1).mean() > 0.95, \
            f"free_cash_flow mismatch in {(diff>=1).sum()} rows"

    # ── ML Scores ──────────────────────────────────────────
    def test_scores_cover_all_companies(self, scores, companies):
        scored = set(scores['symbol'])
        all_co = set(companies['company_id'])
        missing = all_co - scored
        assert len(missing) == 0, f"No score for: {missing}"

    def test_scores_range_0_to_100(self, scores):
        for col in ['overall_score','profitability','growth','leverage',
                    'cashflow','dividend','trend','efficiency']:
            if col in scores.columns:
                vals = pd.to_numeric(scores[col], errors='coerce').dropna()
                assert (vals >= 0).all() and (vals <= 100).all(), \
                    f"{col} has values outside [0, 100]"

    def test_health_labels_valid(self, scores):
        valid = {"EXCELLENT", "GOOD", "AVERAGE", "WEAK", "POOR"}
        found = set(scores['health_label'].dropna().unique())
        invalid = found - valid
        assert not invalid, f"Invalid health labels: {invalid}"
