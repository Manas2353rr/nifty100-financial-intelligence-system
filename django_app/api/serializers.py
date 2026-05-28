"""
DRF Serializers — Nifty 100 Financial Intelligence API
"""

from rest_framework import serializers
from api.models import (
    Company, Year, ProfitLoss, BalanceSheet,
    CashFlow, Analysis, MLScore, ProsCons, Document,
)


# ══════════════════════════════════════════════════════════════
# DIMENSION SERIALIZERS
# ══════════════════════════════════════════════════════════════

class CompanyListSerializer(serializers.ModelSerializer):
    """Compact serializer for list views — no heavy text fields."""
    class Meta:
        model  = Company
        fields = [
            "symbol", "company_name", "sector", "sub_sector",
            "face_value", "book_value", "roce_pct", "roe_pct",
            "company_logo", "website",
        ]


class CompanyDetailSerializer(serializers.ModelSerializer):
    """Full serializer for single-company detail view."""
    latest_health_score = serializers.SerializerMethodField()
    latest_health_label = serializers.SerializerMethodField()

    class Meta:
        model  = Company
        fields = [
            "symbol", "company_name", "sector", "sub_sector",
            "company_logo", "website", "chart_link", "nse_url", "bse_url",
            "face_value", "book_value", "roce_pct", "roe_pct",
            "about_company", "latest_health_score", "latest_health_label",
        ]

    def get_latest_health_score(self, obj):
        score = MLScore.objects.filter(symbol=obj).order_by("-computed_at").first()
        return float(score.overall_score) if score and score.overall_score else None

    def get_latest_health_label(self, obj):
        score = MLScore.objects.filter(symbol=obj).order_by("-computed_at").first()
        return score.health_label if score else None


# ══════════════════════════════════════════════════════════════
# FACT SERIALIZERS
# ══════════════════════════════════════════════════════════════

class ProfitLossSerializer(serializers.ModelSerializer):
    symbol = serializers.CharField(source="symbol_id")

    class Meta:
        model  = ProfitLoss
        fields = [
            "symbol", "year_label",
            "sales", "expenses", "operating_profit", "opm_pct",
            "other_income", "interest", "depreciation",
            "profit_before_tax", "tax_pct", "net_profit",
            "eps", "dividend_payout_pct",
            # Computed
            "net_profit_margin_pct", "expense_ratio_pct",
            "interest_coverage", "asset_turnover", "return_on_assets",
        ]


class BalanceSheetSerializer(serializers.ModelSerializer):
    symbol = serializers.CharField(source="symbol_id")

    class Meta:
        model  = BalanceSheet
        fields = [
            "symbol", "year_label",
            "equity_capital", "reserves", "total_equity",
            "borrowings", "other_liabilities", "total_liabilities",
            "fixed_assets", "cwip", "investments", "other_assets", "total_assets",
            "debt_to_equity", "equity_ratio",
        ]


class CashFlowSerializer(serializers.ModelSerializer):
    symbol = serializers.CharField(source="symbol_id")

    class Meta:
        model  = CashFlow
        fields = [
            "symbol", "year_label",
            "operating_activity", "investing_activity",
            "financing_activity", "net_cash_flow",
            "free_cash_flow", "cash_conversion_ratio",
        ]


class AnalysisSerializer(serializers.ModelSerializer):
    symbol = serializers.CharField(source="symbol_id")

    class Meta:
        model  = Analysis
        fields = [
            "symbol", "period_label",
            "compounded_sales_growth_pct", "compounded_profit_growth_pct",
            "stock_price_cagr_pct", "roe_pct",
        ]


class MLScoreSerializer(serializers.ModelSerializer):
    symbol       = serializers.CharField(source="symbol_id")
    company_name = serializers.CharField(source="symbol.company_name", read_only=True)
    sector       = serializers.CharField(source="symbol.sector",       read_only=True)

    class Meta:
        model  = MLScore
        fields = [
            "symbol", "company_name", "sector",
            "overall_score", "profitability_score", "growth_score",
            "leverage_score", "cashflow_score", "dividend_score", "trend_score",
            "health_label", "computed_at",
        ]


class ProsConsSerializer(serializers.ModelSerializer):
    symbol = serializers.CharField(source="symbol_id")

    class Meta:
        model  = ProsCons
        fields = ["symbol", "is_pro", "insight_text", "source", "generated_at"]


class DocumentSerializer(serializers.ModelSerializer):
    symbol = serializers.CharField(source="symbol_id")

    class Meta:
        model  = Document
        fields = ["symbol", "report_year", "annual_report_url"]


# ══════════════════════════════════════════════════════════════
# COMPOSITE SERIALIZERS (for single-company full-data endpoint)
# ══════════════════════════════════════════════════════════════

class CompanyFullSerializer(serializers.ModelSerializer):
    """
    Single endpoint that returns everything about one company.
    Used by the channel partner API and the website company page.
    """
    profit_loss   = serializers.SerializerMethodField()
    balance_sheet = serializers.SerializerMethodField()
    cash_flow     = serializers.SerializerMethodField()
    analysis      = serializers.SerializerMethodField()
    health_score  = serializers.SerializerMethodField()
    pros_cons     = serializers.SerializerMethodField()
    documents     = serializers.SerializerMethodField()

    class Meta:
        model  = Company
        fields = [
            "symbol", "company_name", "sector", "sub_sector",
            "company_logo", "website", "chart_link", "nse_url", "bse_url",
            "face_value", "book_value", "roce_pct", "roe_pct", "about_company",
            "profit_loss", "balance_sheet", "cash_flow",
            "analysis", "health_score", "pros_cons", "documents",
        ]

    def get_profit_loss(self, obj):
        qs = ProfitLoss.objects.filter(symbol=obj).order_by("year__sort_order")
        return ProfitLossSerializer(qs, many=True).data

    def get_balance_sheet(self, obj):
        qs = BalanceSheet.objects.filter(symbol=obj).order_by("year__sort_order")
        return BalanceSheetSerializer(qs, many=True).data

    def get_cash_flow(self, obj):
        qs = CashFlow.objects.filter(symbol=obj).order_by("year__sort_order")
        return CashFlowSerializer(qs, many=True).data

    def get_analysis(self, obj):
        qs = Analysis.objects.filter(symbol=obj)
        return AnalysisSerializer(qs, many=True).data

    def get_health_score(self, obj):
        score = MLScore.objects.filter(symbol=obj).order_by("-computed_at").first()
        return MLScoreSerializer(score).data if score else None

    def get_pros_cons(self, obj):
        qs = ProsCons.objects.filter(symbol=obj).order_by("-is_pro")
        return ProsConsSerializer(qs, many=True).data

    def get_documents(self, obj):
        qs = Document.objects.filter(symbol=obj).order_by("-report_year")
        return DocumentSerializer(qs, many=True).data


# ══════════════════════════════════════════════════════════════
# SECTOR AGGREGATION SERIALIZER
# ══════════════════════════════════════════════════════════════

class SectorSummarySerializer(serializers.Serializer):
    sector            = serializers.CharField()
    company_count     = serializers.IntegerField()
    avg_net_margin    = serializers.FloatField(allow_null=True)
    avg_opm           = serializers.FloatField(allow_null=True)
    avg_dte           = serializers.FloatField(allow_null=True)
    avg_health_score  = serializers.FloatField(allow_null=True)
    total_revenue     = serializers.FloatField(allow_null=True)
    total_net_profit  = serializers.FloatField(allow_null=True)
