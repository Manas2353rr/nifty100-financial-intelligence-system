"""
Core Website Views — Nifty 100 Financial Intelligence
======================================================
Public-facing website that displays company dashboards
using Chart.js, powered by the REST API.

Pages:
  /                       → Homepage: leaderboard + sector summary
  /companies/             → Company browser with search/filter
  /companies/{symbol}/    → Company deep-dive page
  /sectors/               → Sector comparison
"""

from django.shortcuts import render, get_object_or_404
from django.db.models import Avg, Count, OuterRef, Subquery
from django.views.decorators.cache import cache_page
from django.utils.decorators import method_decorator
from django.views import View

from api.models import Company, ProfitLoss, BalanceSheet, CashFlow, MLScore, Analysis


# ── Shared helpers ────────────────────────────────────────────

def _latest_scores():
    """Subquery: latest ML score per company."""
    return MLScore.objects.filter(
        symbol=OuterRef("symbol")
    ).order_by("-computed_at").values("overall_score")[:1]


def _latest_pl_sort(symbol_ref=None):
    """Subquery: sort_order of most recent non-TTM P&L row."""
    qs = ProfitLoss.objects.filter(year__is_ttm=False)
    if symbol_ref:
        qs = qs.filter(symbol=symbol_ref)
    return qs.order_by("-year__sort_order").values("year__sort_order")[:1]


# ══════════════════════════════════════════════════════════════
# HOME PAGE
# ══════════════════════════════════════════════════════════════

class HomeView(View):
    template_name = "core/index.html"

    @method_decorator(cache_page(60 * 5))
    def get(self, request):
        # Top 10 companies by health score
        top_companies = (
            Company.objects
            .annotate(health_score=Subquery(_latest_scores()))
            .filter(health_score__isnull=False)
            .order_by("-health_score")[:10]
        )

        # Health label distribution
        label_counts = {}
        for label in ["EXCELLENT", "GOOD", "AVERAGE", "WEAK", "POOR"]:
            label_counts[label] = MLScore.objects.filter(
                health_label=label,
                id__in=MLScore.objects.filter(
                    symbol=OuterRef("symbol")
                ).order_by("-computed_at").values("id")[:1]
            ).count()

        # Sector company counts
        sector_data = (
            Company.objects
            .filter(sector__isnull=False)
            .values("sector")
            .annotate(count=Count("symbol"))
            .order_by("-count")
        )

        # Universe stats
        latest_scores = MLScore.objects.filter(
            id__in=MLScore.objects.filter(
                symbol=OuterRef("symbol")
            ).order_by("-computed_at").values("id")[:1]
        )
        universe_avg = latest_scores.aggregate(avg=Avg("overall_score"))["avg"]

        context = {
            "top_companies":  top_companies,
            "label_counts":   label_counts,
            "sector_data":    list(sector_data),
            "universe_avg":   round(universe_avg, 1) if universe_avg else 0,
            "total_companies": Company.objects.count(),
            "page": "home",
        }
        return render(request, self.template_name, context)


# ══════════════════════════════════════════════════════════════
# COMPANY LIST
# ══════════════════════════════════════════════════════════════

class CompanyListView(View):
    template_name = "core/companies.html"

    @method_decorator(cache_page(60 * 5))
    def get(self, request):
        sector = request.GET.get("sector", "")
        search = request.GET.get("q",      "")
        sort   = request.GET.get("sort",   "health_score")

        companies = (
            Company.objects
            .annotate(health_score=Subquery(_latest_scores()))
        )

        if sector:
            companies = companies.filter(sector__iexact=sector)
        if search:
            companies = companies.filter(
                company_name__icontains=search
            ) | companies.filter(symbol__icontains=search)

        # Sorting
        sort_map = {
            "health_score": "-health_score",
            "name":         "company_name",
            "sector":       "sector",
        }
        companies = companies.order_by(sort_map.get(sort, "-health_score"))

        sectors = (
            Company.objects
            .filter(sector__isnull=False)
            .values_list("sector", flat=True)
            .distinct()
            .order_by("sector")
        )

        context = {
            "companies":      companies,
            "sectors":        list(sectors),
            "selected_sector": sector,
            "search":         search,
            "sort":           sort,
            "page":           "companies",
        }
        return render(request, self.template_name, context)


# ══════════════════════════════════════════════════════════════
# COMPANY DETAIL
# ══════════════════════════════════════════════════════════════

class CompanyDetailView(View):
    template_name = "core/company_detail.html"

    @method_decorator(cache_page(60 * 5))
    def get(self, request, symbol):
        company = get_object_or_404(Company, symbol=symbol.upper())

        # P&L history — last 10 non-TTM years
        pl_history = (
            ProfitLoss.objects
            .filter(symbol=company, year__is_ttm=False)
            .order_by("year__sort_order")
            .values(
                "year_label", "sales", "expenses", "operating_profit",
                "opm_pct", "net_profit", "net_profit_margin_pct",
                "eps", "interest_coverage"
            )
        )

        # Balance sheet history
        bs_history = (
            BalanceSheet.objects
            .filter(symbol=company, year__is_ttm=False)
            .order_by("year__sort_order")
            .values(
                "year_label", "total_equity", "borrowings",
                "total_assets", "debt_to_equity", "equity_ratio"
            )
        )

        # Cash flow history
        cf_history = (
            CashFlow.objects
            .filter(symbol=company, year__is_ttm=False)
            .order_by("year__sort_order")
            .values(
                "year_label", "operating_activity",
                "investing_activity", "financing_activity",
                "free_cash_flow"
            )
        )

        # Latest health score
        latest_score = (
            MLScore.objects
            .filter(symbol=company)
            .order_by("-computed_at")
            .first()
        )

        # Analysis / CAGR
        analysis = Analysis.objects.filter(symbol=company)

        # Build JSON-safe chart data
        pl_list   = list(pl_history)
        bs_list   = list(bs_history)
        cf_list   = list(cf_history)

        # Convert Decimal → float for JSON serialisation
        def to_float_dict(lst):
            return [
                {k: float(v) if v is not None and hasattr(v, "__float__") else v
                 for k, v in row.items()}
                for row in lst
            ]

        # Score dimension breakdown for template
        score_dims = {}
        if latest_score:
            score_dims = {
                "Profitability": float(latest_score.profitability_score or 0),
                "Growth":        float(latest_score.growth_score or 0),
                "Leverage":      float(latest_score.leverage_score or 0),
                "Cash Flow":     float(latest_score.cashflow_score or 0),
                "Dividend":      float(latest_score.dividend_score or 0),
                "Trend":         float(latest_score.trend_score or 0),
            }

        context = {
            "company":       company,
            "latest_score":  latest_score,
            "score_dims":    score_dims,
            "analysis":      analysis,
            "pl_data":       to_float_dict(pl_list),
            "bs_data":       to_float_dict(bs_list),
            "cf_data":       to_float_dict(cf_list),
            "page":          "companies",
            "latest_pl":     to_float_dict(pl_list)[-1] if pl_list else None,
            "latest_bs":     to_float_dict(bs_list)[-1] if bs_list else None,
            "latest_cf":     to_float_dict(cf_list)[-1] if cf_list else None,
        }
        return render(request, self.template_name, context)


# ══════════════════════════════════════════════════════════════
# SECTOR PAGE
# ══════════════════════════════════════════════════════════════

class SectorView(View):
    template_name = "core/sectors.html"

    @method_decorator(cache_page(60 * 15))
    def get(self, request):
        sector_stats = (
            Company.objects
            .filter(sector__isnull=False)
            .values("sector")
            .annotate(
                company_count=Count("symbol"),
            )
            .order_by("-company_count")
        )

        context = {
            "sector_stats": list(sector_stats),
            "page":         "sectors",
        }
        return render(request, self.template_name, context)
