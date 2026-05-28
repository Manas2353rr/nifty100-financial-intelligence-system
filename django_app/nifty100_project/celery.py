"""
Celery Configuration — Nifty 100 Financial Intelligence
========================================================
Manages two scheduled tasks:
  1. nightly_etl      — Runs ETL 01 → 02 → 03 every night at 02:00 IST
  2. nightly_ml_score — Runs ML scorer (ETL 04) every night at 03:00 IST
                        (after ETL completes)

Usage:
    # Start worker (from django_app/ directory)
    celery -A nifty100_project.celery worker --loglevel=info

    # Start beat scheduler
    celery -A nifty100_project.celery beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler

    # Or run both together (dev only):
    celery -A nifty100_project.celery worker --beat --loglevel=info
"""

import os
from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nifty100_project.settings")

app = Celery("nifty100")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# ── Beat Schedule ─────────────────────────────────────────────
app.conf.beat_schedule = {

    # ETL pipeline: extract → clean → load  (02:00 IST nightly)
    "nightly-etl": {
        "task":     "api.tasks.run_etl_pipeline",
        "schedule": crontab(hour=2, minute=0),
        "options":  {"queue": "etl"},
    },

    # ML Scorer: runs after ETL   (03:00 IST nightly)
    "nightly-ml-scorer": {
        "task":     "api.tasks.run_ml_scorer",
        "schedule": crontab(hour=3, minute=0),
        "options":  {"queue": "etl"},
    },

    # Health check: ping DB + Redis   (every 30 minutes)
    "health-check": {
        "task":     "api.tasks.health_check",
        "schedule": crontab(minute="*/30"),
        "options":  {"queue": "default"},
    },
}

app.conf.task_routes = {
    "api.tasks.run_etl_pipeline": {"queue": "etl"},
    "api.tasks.run_ml_scorer":    {"queue": "etl"},
    "api.tasks.health_check":     {"queue": "default"},
}

app.conf.timezone = "Asia/Kolkata"
