"""
Django Admin — Nifty 100 Financial Intelligence
================================================
Registers all models in the admin panel for easy data browsing,
search, and manual data corrections without writing SQL.
"""

from django.contrib import admin
from api.models import (
    Company, Year, HealthLabel,
    ProfitLoss, BalanceSheet, CashFlow,
    Analysis, MLScore, ProsCons, Document,
)


# ── Admin site branding ───────────────────────────────────────
admin.site.site_header = "Nifty 100 Financial Intelligence"
admin.site.site_title  = "Nifty 100 Admin"
admin.site.index_title = "Data Management"


# ══════════════════════════════════════════════════════════════
# DIMENSION ADMINS
# ══════════════════════════════════════════════════════════════

@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display   = ["symbol", "company_name", "sector", "sub_sector", "roce_pct", "roe_pct"]
    list_filter    = ["sector", "sub_sector"]
    search_fields  = ["symbol", "company_name", "sector"]
    ordering       = ["company_name"]
    readonly_fields = ["created_at", "updated_at"]

    fieldsets = (
        ("Identity", {
            "fields": ("symbol", "company_name", "sector", "sub_sector")
        }),
        ("Links", {
            "fields": ("company_logo", "website", "chart_link", "nse_url", "bse_url"),
            "classes": ("collapse",),
        }),
        ("Financials", {
            "fields": ("face_value", "book_value", "roce_pct", "roe_pct")
        }),
        ("About", {
            "fields": ("about_company",),
            "classes": ("collapse",),
        }),
        ("Metadata", {
            "fields": ("created_at", "updated_at"),
            "classes": ("collapse",),
        }),
    )


@admin.register(Year)
class YearAdmin(admin.ModelAdmin):
    list_display  = ["year_label", "fiscal_year", "month", "is_ttm", "is_partial", "sort_order"]
    list_filter   = ["is_ttm", "is_partial", "month"]
    ordering      = ["sort_order"]
    search_fields = ["year_label"]


@admin.register(HealthLabel)
class HealthLabelAdmin(admin.ModelAdmin):
    list_display = ["label_name", "min_score", "max_score", "color_hex"]
    ordering     = ["-min_score"]


# ══════════════════════════════════════════════════════════════
# FACT ADMINS
# ══════════════════════════════════════════════════════════════

@admin.register(ProfitLoss)
class ProfitLossAdmin(admin.ModelAdmin):
    list_display   = [
        "symbol_id", "year_label", "sales", "net_profit",
        "opm_pct", "net_profit_margin_pct", "eps",
    ]
    list_filter    = ["year__is_ttm", "year__fiscal_year"]
    search_fields  = ["symbol__symbol", "symbol__company_name", "year_label"]
    ordering       = ["symbol_id", "year__sort_order"]
    readonly_fields = ["created_at"]

    # Prevent full table load — require search/filter
    show_full_result_count = False

    fieldsets = (
        ("Key", {"fields": ("symbol", "year", "year_label")}),
        ("Income", {
            "fields": ("sales", "expenses", "operating_profit", "opm_pct",
                       "other_income", "interest", "depreciation",
                       "profit_before_tax", "tax_pct", "net_profit", "eps",
                       "dividend_payout_pct")
        }),
        ("Computed", {
            "fields": ("net_profit_margin_pct", "expense_ratio_pct",
                       "interest_coverage", "asset_turnover", "return_on_assets"),
            "classes": ("collapse",),
        }),
    )


@admin.register(BalanceSheet)
class BalanceSheetAdmin(admin.ModelAdmin):
    list_display   = [
        "symbol_id", "year_label", "total_assets", "total_equity",
        "borrowings", "debt_to_equity",
    ]
    list_filter    = ["year__fiscal_year", "year__is_ttm"]
    search_fields  = ["symbol__symbol", "symbol__company_name"]
    ordering       = ["symbol_id", "year__sort_order"]
    readonly_fields = ["created_at"]
    show_full_result_count = False


@admin.register(CashFlow)
class CashFlowAdmin(admin.ModelAdmin):
    list_display   = [
        "symbol_id", "year_label",
        "operating_activity", "free_cash_flow", "cash_conversion_ratio",
    ]
    list_filter    = ["year__fiscal_year", "year__is_ttm"]
    search_fields  = ["symbol__symbol", "symbol__company_name"]
    ordering       = ["symbol_id", "year__sort_order"]
    readonly_fields = ["created_at"]
    show_full_result_count = False


@admin.register(Analysis)
class AnalysisAdmin(admin.ModelAdmin):
    list_display  = [
        "symbol_id", "period_label",
        "compounded_sales_growth_pct", "compounded_profit_growth_pct",
        "stock_price_cagr_pct", "roe_pct",
    ]
    list_filter   = ["period_label"]
    search_fields = ["symbol__symbol", "symbol__company_name"]
    ordering      = ["symbol_id", "period_label"]


@admin.register(MLScore)
class MLScoreAdmin(admin.ModelAdmin):
    list_display  = [
        "symbol_id", "health_label", "overall_score",
        "profitability_score", "growth_score", "leverage_score",
        "cashflow_score", "trend_score", "computed_at",
    ]
    list_filter   = ["health_label", "model_version"]
    search_fields = ["symbol__symbol", "symbol__company_name"]
    ordering      = ["-computed_at", "-overall_score"]
    readonly_fields = ["computed_at", "created_at"]

    def get_queryset(self, request):
        # Only show latest score per company by default
        from django.db.models import OuterRef, Subquery
        latest = MLScore.objects.filter(
            symbol=OuterRef("symbol")
        ).order_by("-computed_at").values("id")[:1]
        return super().get_queryset(request).filter(id__in=Subquery(latest))


@admin.register(ProsCons)
class ProsConsAdmin(admin.ModelAdmin):
    list_display  = ["symbol_id", "is_pro", "source", "insight_text", "generated_at"]
    list_filter   = ["is_pro", "source"]
    search_fields = ["symbol__symbol", "insight_text"]
    ordering      = ["symbol_id", "-is_pro"]


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display  = ["symbol_id", "report_year", "annual_report_url"]
    list_filter   = ["report_year"]
    search_fields = ["symbol__symbol", "symbol__company_name"]
    ordering      = ["symbol_id", "-report_year"]
