from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

from flask import Blueprint, current_app
from sqlalchemy import text

from app.extensions import db
from app.utils.errors import AppError
from app.utils.http import success

health_bp = Blueprint("health", __name__, url_prefix="/health")


@health_bp.get("/live")
def live():
    return success(
        {
            "status": "ok",
            "service": "social-publisher-api",
            "version": "1.0.0",
            "environment": current_app.config.get("ENV", "production"),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )


@health_bp.get("/ready")
def ready():
    started = time.perf_counter()
    try:
        db.session.execute(text("SELECT 1"))
    except Exception as exc:
        current_app.logger.error("Database readiness check failed: %s", type(exc).__name__)
        raise AppError(
            "The database is not ready.",
            code="DATABASE_UNAVAILABLE",
            status_code=503,
            details={"checks": {"database": {"status": "down"}}},
        ) from exc

    storage = Path(current_app.config["STORAGE_ROOT"])
    storage_ready = storage.is_dir() and (storage / "media").is_dir() and (storage / "thumbnails").is_dir()
    if not storage_ready:
        raise AppError(
            "Local media storage is not ready.",
            code="STORAGE_UNAVAILABLE",
            status_code=503,
            details={"checks": {"storage": {"status": "down"}}},
        )
    return success(
        {
            "status": "ready",
            "checks": {
                "database": {"status": "up", "latency_ms": round((time.perf_counter() - started) * 1000, 2)},
                "storage": {"status": "up"},
            },
        }
    )
