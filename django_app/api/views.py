"""
DRF Views — Nifty 100 Financial Intelligence API
=================================================
All endpoints are read-only (GET). Data is managed by ETL scripts.

Endpoints:
  GET /api/companies/                  — list all companies
  GET /api/companies/{symbol}/         — company detail
  GET /api/companies/{symbol}/full/    — full company data (all tables)
  GET /api/companies/{symbol}/pl/      — P&L history
  GET /api/companies/{symbol}/bs/      — Balance sheet history
  GET /api/companies/{symbol}/cf/      — Cash flow history
  GET /api/companies/{symbol}/analysis/— Growth CAGR metrics
  GET /api/companies/{symbol}/score/   — Latest ML health score
  GET /api/companies/{symbol}/docs/    — Annual report links
  GET /api/scores/                     — All companies ranked by health score
  GET /api/scores/leaderboard/         — Top N companies
  GET /api/sectors/                    — Sector summary aggregation
  GET /api/sectors/{sector}/companies/ — Companies in a sector
"""

from django.db.models import Avg, Sum, Count, Q
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page

from rest_framework import viewsets, generics, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema, OpenApiParameter

from api.models import (
    Company, ProfitLoss, BalanceSheet,
    CashFlow, Analysis, MLScore, ProsCons, Document,
)
from api.serializers import (
    CompanyListSerializer, CompanyDetailSerializer, CompanyFullSerializer,
    ProfitLossSerializer, BalanceSheetSerializer, CashFlowSerializer,
    AnalysisSerializer, MLScoreSerializer, ProsConsSerializer,
    DocumentSerializer, SectorSummarySerializer,
)

CACHE_5MIN  = 60 * 5
CACHE_1HOUR = 60 * 60


# ══════════════════════════════════════════════════════════════
# COMPANY ENDPOINTS
# ══════════════════════════════════════════════════════════════

class CompanyViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Company master data. Supports filtering by sector and search by name/symbol.
    """
    queryset         = Company.objects.all()
    filter_backends  = [DjangoFilterBackend]
    filterset_fields = ["sector", "sub_sector"]
    search_fields    = ["symbol", "company_name"]

    def get_serializer_class(self):
        if self.action == "retrieve":
            return CompanyDetailSerializer
        return CompanyListSerializer

    @method_decorator(cache_page(CACHE_5MIN))
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(
        summary="Full company data (all tables in one response)",
        tags=["companies"],
    )
    @action(detail=True, methods=["get"], url_path="full")
    @method_decorator(cache_page(CACHE_5MIN))
    def full(self, request, pk=None):
        """
        Returns the complete financial profile of one company:
        P&L, Balance Sheet, Cash Flow, CAGR analysis, ML score,
        pros/cons, and annual report links — all in one call.

        Ideal for channel partners building company dashboards.
        """
        company = self.get_object()
        serializer = CompanyFullSerializer(company)
        return Response(serializer.data)

    @extend_schema(summary="P&L history", tags=["financials"])
    @action(detail=True, methods=["get"], url_path="pl")
    def profit_loss(self, request, pk=None):
        """Annual Profit & Loss statement. All amounts in ₹ Crore."""
        company = self.get_object()
        qs = ProfitLoss.objects.filter(symbol=company).order_by("year__sort_order")
        # Optional: exclude TTM
        if request.query_params.get("exclude_ttm", "false").lower() == "true":
            qs = qs.filter(year__is_ttm=False)
        return Response(ProfitLossSerializer(qs, many=True).data)

    @extend_schema(summary="Balance sheet history", tags=["financials"])
    @action(detail=True, methods=["get"], url_path="bs")
    def balance_sheet(self, request, pk=None):
        """Annual Balance Sheet. All amounts in ₹ Crore."""
        company = self.get_object()
        qs = BalanceSheet.objects.filter(symbol=company).order_by("year__sort_order")
        return Response(BalanceSheetSerializer(qs, many=True).data)

    @extend_schema(summary="Cash flow history", tags=["financials"])
    @action(detail=True, methods=["get"], url_path="cf")
    def cash_flow(self, request, pk=None):
        """Annual Cash Flow Statement. All amounts in ₹ Crore."""
        company = self.get_object()
        qs = CashFlow.objects.filter(symbol=company).order_by("year__sort_order")
        return Response(CashFlowSerializer(qs, many=True).data)

    @extend_schema(summary="Growth CAGR metrics", tags=["analytics"])
    @action(detail=True, methods=["get"], url_path="analysis")
    def analysis(self, request, pk=None):
        """Compounded growth rates across 10Y / 5Y / 3Y / TTM periods."""
        company = self.get_object()
        qs = Analysis.objects.filter(symbol=company)
        return Response(AnalysisSerializer(qs, many=True).data)

    @extend_schema(summary="Latest ML health score", tags=["scores"])
    @action(detail=True, methods=["get"], url_path="score")
    def score(self, request, pk=None):
        """
        Latest ML-computed health score for the company.
        Returns 7 dimension scores + overall score + health label.
        """
        company = self.get_object()
        ml = MLScore.objects.filter(symbol=company).order_by("-computed_at").first()
        if not ml:
            return Response({"detail": "No score computed yet."}, status=404)
        return Response(MLScoreSerializer(ml).data)

    @extend_schema(summary="Annual report document links", tags=["companies"])
    @action(detail=True, methods=["get"], url_path="docs")
    def documents(self, request, pk=None):
        """BSE annual report PDF links for each available year."""
        company = self.get_object()
        qs = Document.objects.filter(symbol=company).order_by("-report_year")
        return Response(DocumentSerializer(qs, many=True).data)


# ══════════════════════════════════════════════════════════════
# SCORES ENDPOINTS
# ══════════════════════════════════════════════════════════════

class ScoreListView(generics.ListAPIView):
    """
    ML health scores for all companies. Latest score per company.
    Sortable by any dimension score. Filterable by health_label and sector.
    """
    serializer_class = MLScoreSerializer

    @extend_schema(
        summary="All company health scores",
        tags=["scores"],
        parameters=[
            OpenApiParameter("health_label", str,   description="Filter: EXCELLENT | GOOD | AVERAGE | WEAK | POOR"),
            OpenApiParameter("sector",       str,   description="Filter by sector name"),
            OpenApiParameter("ordering",     str,   description="Sort by: overall_score | growth_score | profitability_score etc."),
            OpenApiParameter("min_score",    float, description="Minimum overall score"),
        ],
    )
    def get_queryset(self):
        # Latest score per company via subquery
        from django.db.models import OuterRef, Subquery
        latest_scores = MLScore.objects.filter(
            symbol=OuterRef("symbol")
        ).order_by("-computed_at").values("id")[:1]

        qs = MLScore.objects.filter(id__in=Subquery(latest_scores)) \
                            .select_related("symbol")

        # Filters
        label  = self.request.query_params.get("health_label")
        sector = self.request.query_params.get("sector")
        min_sc = self.request.query_params.get("min_score")

        if label:
            qs = qs.filter(health_label=label.upper())
        if sector:
            qs = qs.filter(symbol__sector__iexact=sector)
        if min_sc:
            try:
                qs = qs.filter(overall_score__gte=float(min_sc))
            except ValueError:
                pass

        # Ordering
        ordering = self.request.query_params.get("ordering", "-overall_score")
        allowed  = {
            "overall_score", "-overall_score",
            "profitability_score", "-profitability_score",
            "growth_score", "-growth_score",
            "leverage_score", "-leverage_score",
            "cashflow_score", "-cashflow_score",
            "trend_score", "-trend_score",
        }
        if ordering in allowed:
            qs = qs.order_by(ordering)
        else:
            qs = qs.order_by("-overall_score")

        return qs

    @method_decorator(cache_page(CACHE_5MIN))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class ScoreLeaderboardView(APIView):
    """Top N companies by overall health score."""

    @extend_schema(
        summary="Health score leaderboard",
        tags=["scores"],
        parameters=[
            OpenApiParameter("n",      int, description="Number of companies to return (default 10, max 100)"),
            OpenApiParameter("sector", str, description="Filter to a specific sector"),
        ],
    )
    @method_decorator(cache_page(CACHE_5MIN))
    def get(self, request):
        from django.db.models import OuterRef, Subquery
        n = min(int(request.query_params.get("n", 10)), 100)

        latest = MLScore.objects.filter(
            symbol=OuterRef("symbol")
        ).order_by("-computed_at").values("id")[:1]

        qs = MLScore.objects.filter(id__in=Subquery(latest)) \
                            .select_related("symbol") \
                            .order_by("-overall_score")

        sector = request.query_params.get("sector")
        if sector:
            qs = qs.filter(symbol__sector__iexact=sector)

        qs = qs[:n]
        return Response({
            "count":   len(qs),
            "results": MLScoreSerializer(qs, many=True).data,
        })


# ══════════════════════════════════════════════════════════════
# SECTOR ENDPOINTS
# ══════════════════════════════════════════════════════════════

class SectorSummaryView(APIView):
    """
    Aggregated financial metrics by sector.
    Returns avg margins, leverage, revenue totals, and health scores.
    """

    @extend_schema(summary="Sector summary aggregation", tags=["sectors"])
    @method_decorator(cache_page(CACHE_1HOUR))
    def get(self, request):
        from django.db.models import OuterRef, Subquery

        # Latest P&L per company (exclude TTM for cleaner sector aggregation)
        latest_pl_sort = ProfitLoss.objects.filter(
            symbol=OuterRef("symbol"),
            year__is_ttm=False
        ).order_by("-year__sort_order").values("year__sort_order")[:1]

        latest_pl = ProfitLoss.objects.filter(
            year__is_ttm=False,
            year__sort_order=Subquery(latest_pl_sort)
        )

        # Aggregate by sector
        sector_data = (
            Company.objects.filter(sector__isnull=False)
            .values("sector")
            .annotate(company_count=Count("symbol"))
        )

        # Build result manually (raw aggregation is cleaner here than ORM gymnastics)
        results = []
        for row in sector_data:
            sector = row["sector"]
            symbols = Company.objects.filter(sector=sector).values_list("symbol", flat=True)

            pl_rows = latest_pl.filter(symbol__in=symbols)
            score_rows = MLScore.objects.filter(
                symbol__in=symbols
            ).order_by("symbol", "-computed_at").distinct("symbol")

            results.append({
                "sector":           sector,
                "company_count":    row["company_count"],
                "avg_net_margin":   _safe_avg(pl_rows, "net_profit_margin_pct"),
                "avg_opm":          _safe_avg(pl_rows, "opm_pct"),
                "avg_dte":          _safe_avg(pl_rows, "debt_to_equity"),    # via B/S join — approximate here
                "avg_health_score": _safe_avg(score_rows, "overall_score"),
                "total_revenue":    _safe_sum(pl_rows, "sales"),
                "total_net_profit": _safe_sum(pl_rows, "net_profit"),
            })

        results.sort(key=lambda x: x["total_revenue"] or 0, reverse=True)
        serializer = SectorSummarySerializer(results, many=True)
        return Response(serializer.data)


class SectorCompaniesView(generics.ListAPIView):
    """List all companies in a specific sector."""
    serializer_class = CompanyListSerializer

    @extend_schema(summary="Companies in a sector", tags=["sectors"])
    def get_queryset(self):
        sector = self.kwargs["sector"]
        return Company.objects.filter(sector__iexact=sector)

    @method_decorator(cache_page(CACHE_5MIN))
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════

def _safe_avg(qs, field: str):
    result = qs.aggregate(v=Avg(field))["v"]
    return round(float(result), 2) if result is not None else None


def _safe_sum(qs, field: str):
    result = qs.aggregate(v=Sum(field))["v"]
    return round(float(result), 2) if result is not None else None
