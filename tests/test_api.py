"""
Tests — Django REST API
========================
Tests all API endpoints for correct status codes, response shapes,
filtering, and data contract compliance.

Run with the full Django test runner (no live DB required for
most tests — we mock the DB layer):

    cd django_app
    python manage.py test api.tests   # Django test runner
    # or
    pytest tests/test_api.py -v       # pytest from repo root

Live integration tests (require PostgreSQL running + ETL done):
    pytest tests/test_api.py -v -m integration
"""

import json
import pytest

# ── Django setup ─────────────────────────────────────────────
import os, sys
from pathlib import Path

DJANGO_APP = Path(__file__).resolve().parent.parent / "django_app"
sys.path.insert(0, str(DJANGO_APP))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nifty100_project.settings")

try:
    import django
    django.setup()
    DJANGO_AVAILABLE = True
except Exception:
    DJANGO_AVAILABLE = False

# ════════════════════════════════════════════════════════════
# URL CONTRACT TESTS (no DB — just check URL patterns resolve)
# ════════════════════════════════════════════════════════════

@pytest.mark.skipif(not DJANGO_AVAILABLE, reason="Django not configured")
class TestURLResolution:
    """Verify all expected URLs resolve without 404 at the URL layer."""

    def test_company_list_url(self):
        from django.urls import reverse
        url = reverse("company-list")
        assert url == "/api/companies/"

    def test_score_list_url(self):
        from django.urls import reverse
        url = reverse("score-list")
        assert url == "/api/scores/"

    def test_score_leaderboard_url(self):
        from django.urls import reverse
        url = reverse("score-leaderboard")
        assert url == "/api/scores/leaderboard/"

    def test_sector_summary_url(self):
        from django.urls import reverse
        url = reverse("sector-summary")
        assert url == "/api/sectors/"

    def test_schema_url_exists(self):
        from django.urls import reverse
        url = reverse("schema")
        assert url == "/api/schema/"

    def test_swagger_url_exists(self):
        from django.urls import reverse
        url = reverse("swagger-ui")
        assert url == "/api/docs/"


# ════════════════════════════════════════════════════════════
# SERIALIZER TESTS (pure unit — no DB)
# ════════════════════════════════════════════════════════════

@pytest.mark.skipif(not DJANGO_AVAILABLE, reason="Django not configured")
class TestSerializers:

    def test_company_list_serializer_fields(self):
        from api.serializers import CompanyListSerializer
        expected = {
            "symbol", "company_name", "sector", "sub_sector",
            "face_value", "book_value", "roce_pct", "roe_pct",
            "company_logo", "website",
        }
        assert set(CompanyListSerializer.Meta.fields) == expected

    def test_pl_serializer_has_computed_fields(self):
        from api.serializers import ProfitLossSerializer
        fields = set(ProfitLossSerializer.Meta.fields)
        computed = {
            "net_profit_margin_pct", "expense_ratio_pct",
            "interest_coverage", "asset_turnover", "return_on_assets",
        }
        missing = computed - fields
        assert not missing, f"Computed fields missing from serializer: {missing}"

    def test_ml_score_serializer_has_all_dimensions(self):
        from api.serializers import MLScoreSerializer
        fields = set(MLScoreSerializer.Meta.fields)
        dims = {
            "profitability_score", "growth_score", "leverage_score",
            "cashflow_score", "dividend_score", "trend_score",
        }
        missing = dims - fields
        assert not missing, f"Dimension scores missing: {missing}"

    def test_sector_summary_serializer_fields(self):
        from api.serializers import SectorSummarySerializer
        s = SectorSummarySerializer(data={
            "sector": "IT", "company_count": 7,
            "avg_net_margin": 22.5, "avg_opm": 28.0, "avg_dte": 0.1,
            "avg_health_score": 58.3, "total_revenue": 450000.0,
            "total_net_profit": 90000.0,
        })
        assert s.is_valid(), s.errors


# ════════════════════════════════════════════════════════════
# FILTER TESTS (unit — verify filter classes are configured)
# ════════════════════════════════════════════════════════════

@pytest.mark.skipif(not DJANGO_AVAILABLE, reason="Django not configured")
class TestFilters:

    def test_company_filter_has_sector(self):
        from api.filters import CompanyFilter
        assert "sector" in CompanyFilter.declared_filters or \
               "sector" in CompanyFilter.Meta.fields

    def test_ml_score_filter_has_health_label(self):
        from api.filters import MLScoreFilter
        assert "health_label" in MLScoreFilter.declared_filters

    def test_ml_score_filter_has_min_score(self):
        from api.filters import MLScoreFilter
        assert "min_score" in MLScoreFilter.declared_filters

    def test_pl_filter_has_exclude_ttm(self):
        from api.filters import ProfitLossFilter
        assert "exclude_ttm" in ProfitLossFilter.declared_filters

    def test_cf_filter_has_positive_fcf(self):
        from api.filters import CashFlowFilter
        assert "positive_fcf" in CashFlowFilter.declared_filters


# ════════════════════════════════════════════════════════════
# INTEGRATION TESTS (require live DB + ETL complete)
# ════════════════════════════════════════════════════════════

@pytest.mark.integration
@pytest.mark.skipif(not DJANGO_AVAILABLE, reason="Django not configured")
class TestAPIEndpointsLive:
    """
    Live integration tests. Run with:
        pytest tests/test_api.py -v -m integration

    Requires:
        - Docker PostgreSQL running
        - ETL 01-04 completed
        - Django configured with correct DB credentials
    """

    @pytest.fixture(scope="class")
    def client(self):
        from django.test import Client
        return Client()

    def test_company_list_returns_200(self, client):
        r = client.get("/api/companies/")
        assert r.status_code == 200

    def test_company_list_returns_array(self, client):
        r = client.get("/api/companies/")
        data = json.loads(r.content)
        results = data.get("results", data)
        assert isinstance(results, list)
        assert len(results) >= 90

    def test_company_list_has_correct_fields(self, client):
        r = client.get("/api/companies/")
        data = json.loads(r.content)
        results = data.get("results", data)
        if results:
            keys = set(results[0].keys())
            assert "symbol"       in keys
            assert "company_name" in keys
            assert "sector"       in keys

    def test_tcs_detail(self, client):
        r = client.get("/api/companies/TCS/")
        assert r.status_code == 200
        data = json.loads(r.content)
        assert data["symbol"] == "TCS"
        assert "company_name" in data
        assert "latest_health_score" in data

    def test_tcs_full_has_all_sections(self, client):
        r = client.get("/api/companies/TCS/full/")
        assert r.status_code == 200
        data = json.loads(r.content)
        for section in ["profit_loss", "balance_sheet", "cash_flow",
                        "analysis", "health_score", "pros_cons", "documents"]:
            assert section in data, f"Missing section: {section}"

    def test_tcs_pl_history(self, client):
        r = client.get("/api/companies/TCS/pl/")
        assert r.status_code == 200
        rows = json.loads(r.content)
        assert len(rows) >= 8
        assert "sales" in rows[0]
        assert "net_profit_margin_pct" in rows[0]

    def test_tcs_pl_exclude_ttm(self, client):
        r_all = client.get("/api/companies/TCS/pl/")
        r_no_ttm = client.get("/api/companies/TCS/pl/?exclude_ttm=true")
        all_years  = {row["year_label"] for row in json.loads(r_all.content)}
        notm_years = {row["year_label"] for row in json.loads(r_no_ttm.content)}
        assert "TTM" not in notm_years
        assert len(notm_years) <= len(all_years)

    def test_score_list_returns_100_companies(self, client):
        r = client.get("/api/scores/")
        data = json.loads(r.content)
        results = data.get("results", data)
        assert len(results) >= 90

    def test_score_filter_by_health_label(self, client):
        r = client.get("/api/scores/?health_label=GOOD")
        data = json.loads(r.content)
        results = data.get("results", data)
        for row in results:
            assert row["health_label"] == "GOOD"

    def test_score_filter_by_min_score(self, client):
        r = client.get("/api/scores/?min_score=60")
        data = json.loads(r.content)
        results = data.get("results", data)
        for row in results:
            assert float(row["overall_score"]) >= 60.0

    def test_score_ordering(self, client):
        r = client.get("/api/scores/?ordering=-overall_score")
        data = json.loads(r.content)
        results = data.get("results", data)
        scores = [float(r["overall_score"]) for r in results]
        assert scores == sorted(scores, reverse=True), \
            "Scores not in descending order"

    def test_leaderboard_default_10(self, client):
        r = client.get("/api/scores/leaderboard/")
        assert r.status_code == 200
        data = json.loads(r.content)
        assert data["count"] == 10

    def test_leaderboard_custom_n(self, client):
        r = client.get("/api/scores/leaderboard/?n=5")
        data = json.loads(r.content)
        assert data["count"] == 5

    def test_sector_summary_returns_all_sectors(self, client):
        r = client.get("/api/sectors/")
        assert r.status_code == 200
        data = json.loads(r.content)
        sectors = {d["sector"] for d in data}
        assert "IT" in sectors
        assert "Banking" in sectors

    def test_sector_summary_has_numeric_fields(self, client):
        r = client.get("/api/sectors/")
        data = json.loads(r.content)
        for row in data:
            assert isinstance(row["company_count"], int)
            if row["total_revenue"] is not None:
                assert isinstance(row["total_revenue"], float)

    def test_sector_companies_filter(self, client):
        r = client.get("/api/sectors/IT/companies/")
        assert r.status_code == 200
        data = json.loads(r.content)
        results = data.get("results", data)
        for co in results:
            assert co["sector"] == "IT", f"{co['symbol']} is not IT"

    def test_unknown_company_returns_404(self, client):
        r = client.get("/api/companies/NOTEXIST/")
        assert r.status_code == 404

    def test_swagger_ui_loads(self, client):
        r = client.get("/api/docs/")
        assert r.status_code == 200

    def test_openapi_schema_is_valid_json(self, client):
        r = client.get("/api/schema/")
        assert r.status_code == 200
        schema = json.loads(r.content)
        assert "paths" in schema
        assert "/api/companies/" in schema["paths"]
