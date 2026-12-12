from __future__ import annotations

import atexit

from apscheduler.schedulers.background import BackgroundScheduler


def run_publication_worker(app) -> None:
    from app.services.publication_orchestrator import PublicationOrchestrator

    with app.app_context():
        try:
            PublicationOrchestrator().process_batch(limit=20)
        except Exception as exc:
            app.logger.error("Publication worker iteration failed: %s", type(exc).__name__)


def recover_worker_locks(app) -> None:
    from app.services.publication_orchestrator import PublicationOrchestrator

    with app.app_context():
        try:
            PublicationOrchestrator().recover_stale_locks()
        except Exception as exc:
            app.logger.error("Worker recovery iteration failed: %s", type(exc).__name__)


def start_scheduler(app) -> BackgroundScheduler:
    existing = app.extensions.get("social_publisher_scheduler")
    if existing and existing.running:
        return existing
    scheduler = BackgroundScheduler(daemon=True, timezone="UTC")
    scheduler.add_job(
        run_publication_worker,
        "interval",
        seconds=app.config["PUBLICATION_WORKER_INTERVAL_SECONDS"],
        args=[app],
        id="publication-worker",
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60,
        replace_existing=True,
    )
    scheduler.add_job(
        recover_worker_locks,
        "interval",
        minutes=5,
        args=[app],
        id="publication-lock-recovery",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    scheduler.start()
    app.extensions["social_publisher_scheduler"] = scheduler
    atexit.register(lambda: scheduler.shutdown(wait=False) if scheduler.running else None)
    return scheduler
