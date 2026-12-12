"""Run a standalone worker with: python -m app.workers.worker"""
from __future__ import annotations

import time

from app import create_app
from app.services.publication_orchestrator import PublicationOrchestrator

app = create_app()

with app.app_context():
    PublicationOrchestrator().recover_stale_locks()
    while True:
        processed = PublicationOrchestrator().process_batch(limit=50)
        if not processed:
            time.sleep(app.config["PUBLICATION_WORKER_INTERVAL_SECONDS"])
