"""
DRF FilterSets — Nifty 100 Financial Intelligence API
======================================================
Provides rich query-parameter filtering for all list endpoints.

Examples:
  /api/companies/?sector=IT
  /api/companies/?sector=Banking&search=HDFC
  /api/companies/{sym}/pl/?year_label=Mar+2024
  /api/companies/{sym}/pl/?fiscal_year=2024&exclude_ttm=true
  /api/scores/?health_label=GOOD&min_score=60&ordering=-growth_score
  /api/scores/?sector=Pharma
"""

import django_filters
from django_filters import rest_framework as filters

from api.models import (
    Company, ProfitLoss, BalanceSheet,
    CashFlow, Analysis, MLScore,
)


# ══════════════════════════════════════════════════════════════
# COMPANY FILTER
# ══════════════════════════════════════════════════════════════

class CompanyFilter(filters.FilterSet):
    sector     = filters.CharFilter(lookup_expr="iexact")
    sub_sector = filters.CharFilter(lookup_expr="iexact")
    search     = filters.CharFilter(method="filter_search", label="Search symbol or name")

    # Numeric range filters
    min_roce   = filters.NumberFilter(field_name="roce_pct", lookup_expr="gte")
    max_roce   = filters.NumberFilter(field_name="roce_pct", lookup_expr="lte")
    min_roe    = filters.NumberFilter(field_name="roe_pct",  lookup_expr="gte")
    max_roe    = filters.NumberFilter(field_name="roe_pct",  lookup_expr="lte")

    def filter_search(self, queryset, name, value):
        return queryset.filter(
            django_filters.Q(symbol__icontains=value) |
            django_filters.Q(company_name__icontains=value)
        )

    class Meta:
        model  = Company
        fields = ["sector", "sub_sector"]


# ══════════════════════════════════════════════════════════════
# PROFIT & LOSS FILTER
# ══════════════════════════════════════════════════════════════

class ProfitLossFilter(filters.FilterSet):
    year_label   = filters.CharFilter(lookup_expr="iexact")
    fiscal_year  = filters.NumberFilter(field_name="year__fiscal_year", lookup_expr="exact")
    exclude_ttm  = filters.BooleanFilter(field_name="year__is_ttm", lookup_expr="exact",
                                          exclude=True, label="Exclude TTM rows")
    from_year    = filters.NumberFilter(field_name="year__sort_order", lookup_expr="gte",
                                         label="From sort_order (YYYYMM)")
    to_year      = filters.NumberFilter(field_name="year__sort_order", lookup_expr="lte",
                                         label="To sort_order (YYYYMM)")
    min_sales    = filters.NumberFilter(field_name="sales",      lookup_expr="gte")
    min_margin   = filters.NumberFilter(field_name="net_profit_margin_pct", lookup_expr="gte")
    min_opm      = filters.NumberFilter(field_name="opm_pct",    lookup_expr="gte")

    class Meta:
        model  = ProfitLoss
        fields = ["year_label", "fiscal_year"]


# ══════════════════════════════════════════════════════════════
# BALANCE SHEET FILTER
# ══════════════════════════════════════════════════════════════

class BalanceSheetFilter(filters.FilterSet):
    year_label  = filters.CharFilter(lookup_expr="iexact")
    fiscal_year = filters.NumberFilter(field_name="year__fiscal_year")
    exclude_ttm = filters.BooleanFilter(field_name="year__is_ttm", exclude=True)
    max_dte     = filters.NumberFilter(field_name="debt_to_equity", lookup_expr="lte",
                                        label="Max Debt-to-Equity")
    min_dte     = filters.NumberFilter(field_name="debt_to_equity", lookup_expr="gte")

    class Meta:
        model  = BalanceSheet
        fields = ["year_label"]


# ══════════════════════════════════════════════════════════════
# CASH FLOW FILTER
# ══════════════════════════════════════════════════════════════

class CashFlowFilter(filters.FilterSet):
    year_label     = filters.CharFilter(lookup_expr="iexact")
    fiscal_year    = filters.NumberFilter(field_name="year__fiscal_year")
    exclude_ttm    = filters.BooleanFilter(field_name="year__is_ttm", exclude=True)
    positive_fcf   = filters.BooleanFilter(method="filter_positive_fcf",
                                            label="Only positive FCF years")

    def filter_positive_fcf(self, queryset, name, value):
        if value:
            return queryset.filter(free_cash_flow__gt=0)
        return queryset.filter(free_cash_flow__lt=0)

    class Meta:
        model  = CashFlow
        fields = ["year_label"]


# ══════════════════════════════════════════════════════════════
# ANALYSIS FILTER
# ══════════════════════════════════════════════════════════════

class AnalysisFilter(filters.FilterSet):
    period = filters.ChoiceFilter(
        field_name="period_label",
        choices=[
            ("10Y",  "10 Years"),
            ("5Y",   "5 Years"),
            ("3Y",   "3 Years"),
            ("TTM",  "TTM"),
            ("1Y",   "1 Year"),
        ],
        label="Growth period"
    )
    min_sales_growth  = filters.NumberFilter(
        field_name="compounded_sales_growth_pct", lookup_expr="gte")
    min_profit_growth = filters.NumberFilter(
        field_name="compounded_profit_growth_pct", lookup_expr="gte")

    class Meta:
        model  = Analysis
        fields = ["period_label"]


# ══════════════════════════════════════════════════════════════
# ML SCORE FILTER
# ══════════════════════════════════════════════════════════════

class MLScoreFilter(filters.FilterSet):
    health_label = filters.ChoiceFilter(
        choices=[
            ("EXCELLENT", "Excellent (80–100)"),
            ("GOOD",      "Good (60–80)"),
            ("AVERAGE",   "Average (40–60)"),
            ("WEAK",      "Weak (20–40)"),
            ("POOR",      "Poor (0–20)"),
        ]
    )
    sector     = filters.CharFilter(field_name="symbol__sector",     lookup_expr="iexact")
    sub_sector = filters.CharFilter(field_name="symbol__sub_sector", lookup_expr="iexact")

    # Score range filters for each dimension
    min_score         = filters.NumberFilter(field_name="overall_score",       lookup_expr="gte")
    max_score         = filters.NumberFilter(field_name="overall_score",       lookup_expr="lte")
    min_profitability = filters.NumberFilter(field_name="profitability_score", lookup_expr="gte")
    min_growth        = filters.NumberFilter(field_name="growth_score",        lookup_expr="gte")
    min_cashflow      = filters.NumberFilter(field_name="cashflow_score",      lookup_expr="gte")
    max_leverage      = filters.NumberFilter(field_name="leverage_score",      lookup_expr="lte",
                                              label="Max leverage score (lower = more debt)")
    min_trend         = filters.NumberFilter(field_name="trend_score",         lookup_expr="gte")

    class Meta:
        model  = MLScore
        fields = ["health_label"]
