"""Run the pipeline twice on an empty, migrated database and print raw results as JSON.

The second run uses the same CSVs to show that identical rows are skipped, not
inserted again. Requires DATABASE_URL; refuses a database that already has data.
"""
import json
import os
import platform
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

if not os.getenv("DATABASE_URL"):
    raise SystemExit("Set DATABASE_URL to an empty, migrated database first.")

from sqlalchemy import func, select, text

from app.config import sales_window_end_mode
from app.db import SessionLocal, engine
from app.main import inventory_rows, sales_window
from app.models import PipelineRun, PipelineStage, Product, ReplenishmentRecommendation
from app.pipeline import DATASETS, STAGES, execute_pipeline


def run_once() -> dict:
    with SessionLocal.begin() as db:
        run = PipelineRun(status="RUNNING", records_processed=0, rejected=0, duration_ms=0)
        db.add(run)
        db.flush()
        run_id = run.run_id
        for order, name in enumerate(STAGES, 1):
            db.add(PipelineStage(run_id=run_id, stage_name=name, stage_order=order, status="QUEUED"))
    execute_pipeline(run_id)
    with SessionLocal() as db:
        run = db.get(PipelineRun, run_id)
        if run.status != "SUCCESS":
            raise SystemExit(f"Run {run_id} ended as {run.status}: {run.errors[:3]}")
        report = run.validation_report
        return {
            "status": run.status,
            "duration_seconds": round(run.duration_ms / 1000, 2),
            "datasets": {name: {"extracted": report[name]["input"], "accepted": report[name]["valid"],
                                "rejected": report[name]["rejected"], "inserted": report[name]["inserted"],
                                "skipped_identical": report[name]["skipped_identical"]} for name in DATASETS},
            "totals": report["metrics"],
            "recommendations": report["recommendations"],
            "open_recommendations_in_database": db.scalar(select(func.count()).select_from(
                ReplenishmentRecommendation).where(ReplenishmentRecommendation.status == "open")),
        }


def main() -> None:
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(Product)):
            raise SystemExit("The database already contains products; use an empty one.")
    first, second = run_once(), run_once()
    with SessionLocal() as db:
        risks: dict[str, int] = {}
        for row in inventory_rows(db):
            risks[row["risk"]] = risks.get(row["risk"], 0) + 1
        latest_sale, window_end = sales_window(db)
        version = db.scalar(text("SHOW server_version")) if engine.dialect.name == "postgresql" else None
    print(json.dumps({
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": {"os": platform.platform(), "python": platform.python_version(),
                        "database": engine.dialect.name, "database_version": version},
        "recommendation_window": {"run_date": date.today().isoformat(), "mode": sales_window_end_mode(),
                                  "data_as_of": latest_sale.isoformat(), "window_end": window_end.isoformat()},
        "first_run": first, "second_run": second, "risk_levels": risks,
    }, indent=2))


if __name__ == "__main__":
    main()
