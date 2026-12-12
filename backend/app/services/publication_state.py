from __future__ import annotations

from app.models import Publication, PublicationLog, PublicationStatus, PublicationTarget
from app.models.mixins import utc_now


def log_event(
    publication: Publication,
    event: str,
    message: str,
    *,
    target: PublicationTarget | None = None,
    level: str = "INFO",
    details: dict | None = None,
) -> PublicationLog:
    entry = PublicationLog(
        publication=publication,
        target=target,
        event=event,
        message=message[:1000],
        level=level,
        details=details or {},
    )
    from app.extensions import db

    db.session.add(entry)
    return entry


def transition(target: PublicationTarget, status: PublicationStatus, message: str, *, details: dict | None = None) -> None:
    previous = target.status
    target.status = status.value
    target.updated_at = utc_now()
    if status in {PublicationStatus.PUBLISHED, PublicationStatus.FAILED, PublicationStatus.CANCELLED}:
        target.completed_at = utc_now()
    if status == PublicationStatus.PUBLISHED:
        target.published_at = target.published_at or utc_now()
    log_event(
        target.publication,
        "target.status.changed",
        message,
        target=target,
        details={"from": previous, "to": status.value, **(details or {})},
    )


def recalculate(publication: Publication) -> None:
    statuses = [target.status for target in publication.targets]
    if not statuses:
        publication.status = PublicationStatus.PENDING.value
    elif all(status == PublicationStatus.CANCELLED.value for status in statuses):
        publication.status = PublicationStatus.CANCELLED.value
    elif all(status == PublicationStatus.PUBLISHED.value for status in statuses):
        publication.status = PublicationStatus.PUBLISHED.value
    elif any(status in {PublicationStatus.VALIDATING.value, PublicationStatus.UPLOADING.value, PublicationStatus.PROCESSING.value} for status in statuses):
        publication.status = PublicationStatus.PROCESSING.value
    elif any(status == PublicationStatus.RETRY_PENDING.value for status in statuses):
        publication.status = PublicationStatus.RETRY_PENDING.value
    elif any(status == PublicationStatus.PENDING.value for status in statuses):
        publication.status = PublicationStatus.PENDING.value
    elif any(status == PublicationStatus.FAILED.value for status in statuses):
        publication.status = PublicationStatus.FAILED.value
    else:
        publication.status = PublicationStatus.CANCELLED.value
    terminal = {PublicationStatus.PUBLISHED.value, PublicationStatus.FAILED.value, PublicationStatus.CANCELLED.value}
    publication.completed_at = utc_now() if all(status in terminal for status in statuses) else None
    publication.updated_at = utc_now()
