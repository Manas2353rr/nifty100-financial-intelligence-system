# Nifty 100 Financial Intelligence System

Full-stack financial data platform covering India's top 100 listed companies — 12 years of historical data, 7 Power BI dashboards, ML health scoring, and a REST API.

---

## Architecture

```
Excel/XLSX Files
     │
     ▼
┌─────────────────────────────────────────────────────────┐
│  ETL Pipeline (Python)                                  │
│  01_extract_raw.py → 02_clean_and_transform.py          │
│                    → 03_load_to_warehouse.py            │
│                    → 04_ml_scorer.py                    │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
            ┌───────────────────────┐
            │  PostgreSQL 15        │
            │  Star Schema DW       │
            │  dim_company          │
            │  dim_year             │
            │  fact_profit_loss     │
            │  fact_balance_sheet   │
            │  fact_cash_flow       │
            │  fact_analysis        │
            │  fact_ml_scores       │
            └───────┬───────────────┘
                    │
         ┌──────────┴──────────┐
         ▼                     ▼
  Power BI Desktop       Django REST API
  7 Dashboards           + Celery Scheduler
  (Stream A)             (Stream B + C)
```

---

## Quick Start

### 1. Prerequisites

- Docker Desktop
- Python 3.11+
- Power BI Desktop (Windows)

### 2. Clone and set up environment

```bash
git clone <your-repo>
cd nifty100

cp .env.example .env
# Edit .env if needed (defaults work for local dev)
```

### 3. Start infrastructure

```bash
docker compose up -d
# PostgreSQL → localhost:5432
# Redis      → localhost:6379
# pgAdmin    → http://localhost:5050  (admin@nifty100.local / admin123)
```

### 4. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 5. Run ETL pipeline

```bash
python etl/01_extract_raw.py       # Extract xlsx → csv
python etl/02_clean_and_transform.py  # Clean, normalize, compute
python etl/03_load_to_warehouse.py    # Load to PostgreSQL star schema
python etl/04_ml_scorer.py --no-db   # Score companies (use --no-db for first test)
python etl/04_ml_scorer.py            # Score and write to DB
```

Expected output after ETL 03:
```
✓ dim_company          92 rows
✓ dim_year             68 periods
✓ fact_profit_loss  1,276 rows
✓ fact_balance_sheet 1,312 rows
✓ fact_cash_flow    1,187 rows
✅ All data quality checks passed.
```

### 6. Start Django API

```bash
cd django_app
python manage.py runserver

# API available at: http://localhost:8000/api/
# Swagger docs at:  http://localhost:8000/api/docs/
```

### 7. Start Celery scheduler

```bash
cd django_app

# Terminal 1: Worker
celery -A nifty100_project.celery worker --loglevel=info -Q etl,default

# Terminal 2: Beat scheduler
celery -A nifty100_project.celery beat --loglevel=info
```

### 8. Connect Power BI

1. Open Power BI Desktop
2. Home → Get Data → PostgreSQL
3. Server: `localhost:5432`, Database: `nifty100_dw`
4. Paste queries from `powerbi/powerquery/01_connections.pq`
5. Load DAX measures from `powerbi/dax/01_all_measures.dax`
6. Follow `powerbi/docs/DASHBOARD_GUIDE.md` for layout

---

## API Reference

| Endpoint | Description |
|---|---|
| `GET /api/companies/` | List all 92 companies |
| `GET /api/companies/{symbol}/` | Company detail + health score |
| `GET /api/companies/{symbol}/full/` | Complete financial profile |
| `GET /api/companies/{symbol}/pl/` | P&L history (₹ Crore) |
| `GET /api/companies/{symbol}/bs/` | Balance sheet history |
| `GET /api/companies/{symbol}/cf/` | Cash flow history |
| `GET /api/companies/{symbol}/analysis/` | CAGR metrics |
| `GET /api/companies/{symbol}/score/` | ML health score (7 dimensions) |
| `GET /api/companies/{symbol}/docs/` | Annual report PDF links |
| `GET /api/scores/` | All companies scored, sortable |
| `GET /api/scores/leaderboard/?n=10` | Top N by health score |
| `GET /api/sectors/` | Sector aggregation summary |
| `GET /api/sectors/{sector}/companies/` | Companies in sector |

Interactive Swagger docs: `http://localhost:8000/api/docs/`

---

## Project Structure

```
nifty100/
├── data/
│   ├── raw/n100/          # Source xlsx files
│   ├── raw/               # Extracted CSVs (ETL 01 output)
│   ├── clean/             # Transformed CSVs (ETL 02 output)
│   └── sector_mapping.csv # 92 companies → sectors
│
├── etl/
│   ├── 01_extract_raw.py          # xlsx → CSV
│   ├── 02_clean_and_transform.py  # Clean, normalize, compute
│   ├── 03_load_to_warehouse.py    # Upsert to PostgreSQL
│   └── 04_ml_scorer.py            # ML health scoring
│
├── schema/
│   ├── 01_create_schema.sql       # Star schema DDL
│   └── 02_create_indexes.sql      # Performance indexes
│
├── powerbi/
│   ├── dax/01_all_measures.dax    # All 7 dashboard DAX measures
│   ├── powerquery/01_connections.pq # PostgreSQL M queries
│   └── docs/DASHBOARD_GUIDE.md   # Layout instructions
│
├── django_app/
│   ├── nifty100_project/
│   │   ├── settings.py            # Django config
│   │   ├── urls.py                # Root routing
│   │   └── celery.py              # Celery + beat schedule
│   └── api/
│       ├── models.py              # Unmanaged models (read from DW)
│       ├── serializers.py         # DRF serializers
│       ├── views.py               # API endpoints
│       ├── urls.py                # API routing
│       └── tasks.py               # Celery ETL + ML tasks
│
├── docker-compose.yml             # PostgreSQL + Redis + pgAdmin
├── requirements.txt
└── .env.example
```

---

## ML Health Score — How It Works

Each company receives a 0-100 score across 7 dimensions:

| Dimension | Weight | What it measures |
|---|---|---|
| Profitability | 25% | Net margin, ROA, OPM (3Y avg) |
| Growth | 20% | Sales + profit CAGR, EPS trend |
| Leverage | 15% | D/E ratio, equity ratio |
| Cash Flow | 20% | FCF quality, OCF consistency, cash conversion |
| Dividend | 5% | Payout frequency and amount |
| Trend | 10% | 5Y profit slope (linear regression) |
| Efficiency | 5% | Asset turnover, expense ratio |

Scoring method: percentile ranking across all 100 companies. A score of 70 means the company ranks in the 70th percentile for that dimension. Outliers clipped at 1st/99th percentile.

Health labels: EXCELLENT (≥80) · GOOD (60-80) · AVERAGE (40-60) · WEAK (20-40) · POOR (<20)

---

## Nightly Automation Schedule (IST)

| Time | Task |
|---|---|
| 02:00 | ETL pipeline (extract → clean → load) |
| 03:00 | ML health scorer |
| Every 30m | Health check (DB + Redis ping) |
