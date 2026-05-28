"""
Celery Tasks — Nifty 100 Financial Intelligence
================================================
Three tasks:
  run_etl_pipeline  — runs ETL 01 → 02 → 03 in sequence
  run_ml_scorer     — runs ETL 04 (ML health scoring)
  health_check      — validates DB + Redis connectivity

All tasks use structured logging via loguru and write
results to a run_log table for audit trail.
"""

import os
import sys
import subprocess
from pathlib import Path
from datetime import datetime, timezone

from celery import shared_task
from django.db import connection
from django.core.cache import cache

try:
    from loguru import logger
except ImportError:
    import logging
    logger = logging.getLogger(__name__)

# Path to the ETL scripts (relative to the repo root)
REPO_ROOT  = Path(__file__).resolve().parent.parent.parent
ETL_DIR    = REPO_ROOT / "etl"
PYTHON_BIN = sys.executable   # uses the same venv Python


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════

def _run_script(script_name: str, extra_args: list = None) -> dict:
    """
    Run an ETL script as a subprocess, capturing stdout/stderr.
    Returns a dict with success bool, stdout, stderr, and duration.
    """
    script_path = ETL_DIR / script_name
    if not script_path.exists():
        return {
            "success": False,
            "stdout":  "",
            "stderr":  f"Script not found: {script_path}",
            "duration_s": 0,
        }

    cmd = [PYTHON_BIN, str(script_path)] + (extra_args or [])
    t0  = datetime.now(timezone.utc)

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=3600,          # 1 hour max per script
            cwd=str(REPO_ROOT),
        )
        duration = (datetime.now(timezone.utc) - t0).total_seconds()
        return {
            "success":    result.returncode == 0,
            "stdout":     result.stdout[-5000:],   # last 5KB
            "stderr":     result.stderr[-2000:],
            "duration_s": round(duration, 1),
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "stdout": "", "stderr": "Script timed out (>1h)", "duration_s": 3600}
    except Exception as e:
        return {"success": False, "stdout": "", "stderr": str(e), "duration_s": 0}


def _log_run(task_name: str, result: dict):
    """Write a run record to the database for audit trail."""
    try:
        with connection.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS etl_run_log (
                    id          BIGSERIAL PRIMARY KEY,
                    task_name   VARCHAR(100),
                    started_at  TIMESTAMPTZ DEFAULT NOW(),
                    success     BOOLEAN,
                    duration_s  NUMERIC(10,1),
                    stdout_tail TEXT,
                    stderr_tail TEXT
                )
            """)
            cur.execute("""
                INSERT INTO etl_run_log
                    (task_name, success, duration_s, stdout_tail, stderr_tail)
                VALUES (%s, %s, %s, %s, %s)
            """, [
                task_name,
                result["success"],
                result["duration_s"],
                result["stdout"][-2000:],
                result["stderr"][-500:],
            ])
        connection.commit()
    except Exception as e:
        logger.warning(f"Could not write run log: {e}")


def _clear_api_cache():
    """Invalidate all cached API responses after ETL refresh."""
    try:
        cache.clear()
        logger.info("API cache cleared.")
    except Exception as e:
        logger.warning(f"Cache clear failed: {e}")


# ══════════════════════════════════════════════════════════════
# TASK 1 — ETL Pipeline
# ══════════════════════════════════════════════════════════════

@shared_task(
    bind=True,
    name="api.tasks.run_etl_pipeline",
    max_retries=1,
    default_retry_delay=300,   # retry after 5 min on failure
    soft_time_limit=7200,      # 2 hours
)
def run_etl_pipeline(self):
    """
    Nightly ETL: Extract → Clean → Load to PostgreSQL.
    Runs ETL scripts 01, 02, 03 in sequence.
    On failure of any step, aborts remaining steps and logs the error.
    """
    run_id  = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    summary = {"run_id": run_id, "steps": [], "overall_success": True}

    steps = [
        ("01_extract_raw.py",         "Extract raw XLSX → CSV"),
        ("02_clean_and_transform.py", "Clean & transform"),
        ("03_load_to_warehouse.py",   "Load to PostgreSQL"),
    ]

    logger.info(f"[ETL {run_id}] Starting nightly ETL pipeline")

    for script, label in steps:
        logger.info(f"[ETL {run_id}] Step: {label}")
        result = _run_script(script)
        summary["steps"].append({
            "script":     script,
            "label":      label,
            "success":    result["success"],
            "duration_s": result["duration_s"],
        })
        _log_run(f"etl:{script}", result)

        if not result["success"]:
            logger.error(
                f"[ETL {run_id}] Step FAILED: {label}\n"
                f"STDERR: {result['stderr']}\n"
                f"STDOUT: {result['stdout']}"
            )
            summary["overall_success"] = False
            # Abort remaining steps
            break
        else:
            logger.info(f"[ETL {run_id}] Step OK: {label} ({result['duration_s']}s)")

    if summary["overall_success"]:
        _clear_api_cache()
        logger.info(f"[ETL {run_id}] Pipeline complete ✓")
    else:
        logger.error(f"[ETL {run_id}] Pipeline FAILED. Check etl_run_log.")

    return summary


# ══════════════════════════════════════════════════════════════
# TASK 2 — ML Scorer
# ══════════════════════════════════════════════════════════════

@shared_task(
    bind=True,
    name="api.tasks.run_ml_scorer",
    max_retries=1,
    default_retry_delay=600,
    soft_time_limit=1800,      # 30 minutes
)
def run_ml_scorer(self):
    """
    Nightly ML scoring: Computes health scores for all 100 companies
    and writes results to fact_ml_scores table.
    """
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    logger.info(f"[ML {run_id}] Starting ML health scorer")

    result = _run_script("04_ml_scorer.py")   # --no-db flag NOT passed: writes to DB
    _log_run("ml:04_ml_scorer.py", result)

    if result["success"]:
        _clear_api_cache()
        logger.info(f"[ML {run_id}] Scorer complete ✓ ({result['duration_s']}s)")
    else:
        logger.error(
            f"[ML {run_id}] Scorer FAILED\n"
            f"STDERR: {result['stderr']}\n"
            f"STDOUT: {result['stdout']}"
        )

    return {
        "run_id":     run_id,
        "success":    result["success"],
        "duration_s": result["duration_s"],
        "stderr":     result["stderr"][-500:],
    }


# ══════════════════════════════════════════════════════════════
# TASK 3 — Health Check
# ══════════════════════════════════════════════════════════════

@shared_task(name="api.tasks.health_check")
def health_check():
    """
    Lightweight system health check every 30 minutes.
    Validates PostgreSQL connectivity and Redis cache.
    Returns a status dict — useful for monitoring dashboards.
    """
    status = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "postgres":   False,
        "redis":      False,
        "company_count": 0,
        "latest_score_count": 0,
    }

    # PostgreSQL check
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM dim_company")
            status["company_count"] = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM fact_ml_scores WHERE computed_at > NOW() - INTERVAL '25 hours'")
            status["latest_score_count"] = cur.fetchone()[0]
        status["postgres"] = True
    except Exception as e:
        logger.warning(f"[HealthCheck] PostgreSQL error: {e}")

    # Redis check
    try:
        cache.set("_health_check", "ok", timeout=60)
        if cache.get("_health_check") == "ok":
            status["redis"] = True
    except Exception as e:
        logger.warning(f"[HealthCheck] Redis error: {e}")

    # Alert if scores are stale (missing last night's run)
    if status["postgres"] and status["latest_score_count"] < 90:
        logger.warning(
            f"[HealthCheck] Only {status['latest_score_count']} scores in last 25h. "
            f"ML scorer may have failed."
        )

    logger.info(f"[HealthCheck] {status}")
    return status
