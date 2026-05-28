"""
Django Models — Nifty 100 Financial Intelligence
=================================================
All models use Meta.managed = False so Django does NOT run
migrations against the existing star schema. The ETL scripts
own the schema; Django reads from it.

Table names match the PostgreSQL schema exactly.
"""

from django.db import models


# ══════════════════════════════════════════════════════════════
# DIMENSION MODELS
# ══════════════════════════════════════════════════════════════

class Company(models.Model):
    """dim_company — 92 Nifty 100 companies."""
    symbol        = models.CharField(max_length=20, primary_key=True)
    company_name  = models.CharField(max_length=200)
    sector        = models.CharField(max_length=80,  null=True, blank=True)
    sub_sector    = models.CharField(max_length=80,  null=True, blank=True)
    company_logo  = models.TextField(null=True, blank=True)
    website       = models.TextField(null=True, blank=True)
    chart_link    = models.TextField(null=True, blank=True)
    nse_url       = models.TextField(null=True, blank=True)
    bse_url       = models.TextField(null=True, blank=True)
    face_value    = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    book_value    = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    roce_pct      = models.DecimalField(max_digits=8,  decimal_places=2, null=True)
    roe_pct       = models.DecimalField(max_digits=8,  decimal_places=2, null=True)
    about_company = models.TextField(null=True, blank=True)
    created_at    = models.DateTimeField(auto_now_add=True)
    updated_at    = models.DateTimeField(auto_now=True)

    class Meta:
        managed  = False
        db_table = "dim_company"
        ordering = ["company_name"]

    def __str__(self):
        return f"{self.symbol} — {self.company_name}"


class Year(models.Model):
    """dim_year — fiscal period dimension."""
    year_id     = models.AutoField(primary_key=True)
    year_label  = models.CharField(max_length=20, unique=True)
    fiscal_year = models.SmallIntegerField(null=True)
    month       = models.CharField(max_length=3, null=True)
    is_ttm      = models.BooleanField(default=False)
    is_partial  = models.BooleanField(default=False)
    sort_order  = models.IntegerField()

    class Meta:
        managed  = False
        db_table = "dim_year"
        ordering = ["sort_order"]

    def __str__(self):
        return self.year_label


class HealthLabel(models.Model):
    """dim_health_label — ML score bands."""
    label_id   = models.AutoField(primary_key=True)
    label_name = models.CharField(max_length=20, unique=True)
    min_score  = models.DecimalField(max_digits=5, decimal_places=2)
    max_score  = models.DecimalField(max_digits=5, decimal_places=2)
    color_hex  = models.CharField(max_length=7)

    class Meta:
        managed  = False
        db_table = "dim_health_label"

    def __str__(self):
        return self.label_name


# ══════════════════════════════════════════════════════════════
# FACT MODELS
# ══════════════════════════════════════════════════════════════

class ProfitLoss(models.Model):
    """fact_profit_loss — annual P&L per company. All ₹ Crore."""
    id                    = models.BigAutoField(primary_key=True)
    symbol                = models.ForeignKey(Company, db_column="symbol", to_field="symbol", on_delete=models.CASCADE)
    year                  = models.ForeignKey(Year,    db_column="year_id",  on_delete=models.CASCADE)
    year_label            = models.CharField(max_length=20)
    sales                 = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    expenses              = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    operating_profit      = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    opm_pct               = models.DecimalField(max_digits=8,  decimal_places=2, null=True)
    other_income          = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    interest              = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    depreciation          = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    profit_before_tax     = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    tax_pct               = models.DecimalField(max_digits=8,  decimal_places=2, null=True)
    net_profit            = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    eps                   = models.DecimalField(max_digits=12, decimal_places=2, null=True)
    dividend_payout_pct   = models.DecimalField(max_digits=8,  decimal_places=2, null=True)
    # Computed
    net_profit_margin_pct = models.DecimalField(max_digits=8,  decimal_places=2, null=True)
    expense_ratio_pct     = models.DecimalField(max_digits=8,  decimal_places=2, null=True)
    interest_coverage     = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    asset_turnover        = models.DecimalField(max_digits=10, decimal_places=4, null=True)
    return_on_assets      = models.DecimalField(max_digits=8,  decimal_places=2, null=True)
    created_at            = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed     = False
        db_table    = "fact_profit_loss"
        unique_together = [("symbol", "year")]
        ordering    = ["symbol_id", "year_label"]

    def __str__(self):
        return f"{self.symbol_id} | {self.year_label}"


class BalanceSheet(models.Model):
    """fact_balance_sheet — annual B/S per company. All ₹ Crore."""
    id                = models.BigAutoField(primary_key=True)
    symbol            = models.ForeignKey(Company, db_column="symbol", to_field="symbol", on_delete=models.CASCADE)
    year              = models.ForeignKey(Year,    db_column="year_id",  on_delete=models.CASCADE)
    year_label        = models.CharField(max_length=20)
    equity_capital    = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    reserves          = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    total_equity      = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    borrowings        = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    other_liabilities = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    total_liabilities = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    fixed_assets      = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    cwip              = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    investments       = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    other_assets      = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    total_assets      = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    debt_to_equity    = models.DecimalField(max_digits=10, decimal_places=4, null=True)
    equity_ratio      = models.DecimalField(max_digits=10, decimal_places=4, null=True)
    created_at        = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed     = False
        db_table    = "fact_balance_sheet"
        unique_together = [("symbol", "year")]
        ordering    = ["symbol_id", "year_label"]


class CashFlow(models.Model):
    """fact_cash_flow — annual CF per company. All ₹ Crore."""
    id                    = models.BigAutoField(primary_key=True)
    symbol                = models.ForeignKey(Company, db_column="symbol", to_field="symbol", on_delete=models.CASCADE)
    year                  = models.ForeignKey(Year,    db_column="year_id",  on_delete=models.CASCADE)
    year_label            = models.CharField(max_length=20)
    operating_activity    = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    investing_activity    = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    financing_activity    = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    net_cash_flow         = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    free_cash_flow        = models.DecimalField(max_digits=16, decimal_places=2, null=True)
    cash_conversion_ratio = models.DecimalField(max_digits=10, decimal_places=4, null=True)
    created_at            = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed     = False
        db_table    = "fact_cash_flow"
        unique_together = [("symbol", "year")]
        ordering    = ["symbol_id", "year_label"]


class Analysis(models.Model):
    """fact_analysis — CAGR and growth metrics per company per period."""
    id                           = models.BigAutoField(primary_key=True)
    symbol                       = models.ForeignKey(Company, db_column="symbol", to_field="symbol", on_delete=models.CASCADE)
    period_label                 = models.CharField(max_length=10)
    compounded_sales_growth_pct  = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    compounded_profit_growth_pct = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    stock_price_cagr_pct         = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    roe_pct                      = models.DecimalField(max_digits=8, decimal_places=2, null=True)
    created_at                   = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed     = False
        db_table    = "fact_analysis"
        unique_together = [("symbol", "period_label")]
        ordering    = ["symbol_id", "period_label"]


class MLScore(models.Model):
    """fact_ml_scores — ML-generated health scores."""
    id                  = models.BigAutoField(primary_key=True)
    symbol              = models.ForeignKey(Company, db_column="symbol", to_field="symbol", on_delete=models.CASCADE)
    computed_at         = models.DateTimeField()
    overall_score       = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    profitability_score = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    growth_score        = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    leverage_score      = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    cashflow_score      = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    dividend_score      = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    trend_score         = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    health_label        = models.CharField(max_length=20, null=True)
    model_version       = models.CharField(max_length=20, default="v1.0")
    created_at          = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed  = False
        db_table = "fact_ml_scores"
        ordering = ["-computed_at"]


class ProsCons(models.Model):
    """fact_pros_cons — curated insights per company."""
    id           = models.BigAutoField(primary_key=True)
    symbol       = models.ForeignKey(Company, db_column="symbol", to_field="symbol", on_delete=models.CASCADE)
    is_pro       = models.BooleanField()
    category     = models.CharField(max_length=80, null=True, blank=True)
    insight_text = models.TextField()
    source       = models.CharField(max_length=20, default="MANUAL")
    confidence   = models.DecimalField(max_digits=5, decimal_places=2, null=True)
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed  = False
        db_table = "fact_pros_cons"
        ordering = ["symbol_id", "-is_pro"]


class Document(models.Model):
    """documents — BSE annual report PDF links."""
    id                = models.BigAutoField(primary_key=True)
    symbol            = models.ForeignKey(Company, db_column="symbol", to_field="symbol", on_delete=models.CASCADE)
    report_year       = models.SmallIntegerField()
    annual_report_url = models.TextField()
    created_at        = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed     = False
        db_table    = "documents"
        unique_together = [("symbol", "report_year")]
        ordering    = ["symbol_id", "-report_year"]
