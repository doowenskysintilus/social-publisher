from __future__ import annotations

import hashlib
import json
import re
from datetime import timedelta

from sqlalchemy import select

from app.extensions import db
from app.models import (
    AccountStatus,
    MediaFile,
    MediaStatus,
    Publication,
    Project,
    PublicationStatus,
    PublicationTarget,
    SocialAccount,
    User,
)
from app.models.mixins import utc_now
from app.platforms.registry import load_connectors
from app.schemas.publication import PublicationCreateSchema
from app.security.audit import audit
from app.services.publication_state import log_event, recalculate, transition
from app.services.settings_service import SettingsService
from app.utils.errors import AppError, ConflictError, NotFoundError, ValidationError

IDEMPOTENCY_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


class PublicationService:
    def validate_key(self, key: str | None) -> str:
        if not key or not IDEMPOTENCY_PATTERN.fullmatch(key):
            raise ValidationError("Idempotency-Key must contain 8 to 128 safe characters.", code="IDEMPOTENCY_KEY_REQUIRED")
        return key

    def _media(self, user_id: str, media_id: str | None) -> MediaFile | None:
        if not media_id:
            return None
        media = db.session.scalar(
            select(MediaFile).where(MediaFile.id == media_id, MediaFile.user_id == user_id, MediaFile.deleted_at.is_(None))
        )
        if not media:
            raise NotFoundError("Media file not found.")
        if media.status != MediaStatus.READY.value:
            raise ConflictError("Media processing is not complete.", code="MEDIA_NOT_READY")
        return media

    def _prepare(self, user: User, data: PublicationCreateSchema):
        media = self._media(user.id, data.media_id)
        account_ids = [item.social_account_id for item in data.targets]
        accounts = db.session.scalars(
            select(SocialAccount).where(SocialAccount.id.in_(account_ids), SocialAccount.user_id == user.id, SocialAccount.deleted_at.is_(None))
        ).all()
        by_id = {account.id: account for account in accounts}
        project_pages = None
        if data.project_id:
            project = db.session.scalar(select(Project).where(Project.id == data.project_id, Project.user_id == user.id))
            if not project:
                raise NotFoundError("Project not found.")
            project_pages = {account.id for account in project.accounts}
        prepared = []
        errors = []
        for item in data.targets:
            account = by_id.get(item.social_account_id)
            if not account:
                errors.append({"social_account_id": item.social_account_id, "code": "ACCOUNT_NOT_FOUND", "message": "Connected social account not found."})
                continue
            if project_pages is not None and account.id not in project_pages:
                errors.append({"social_account_id": account.id, "code": "ACCOUNT_NOT_IN_PROJECT", "message": "This page is not part of the selected project."})
                continue
            if account.status != AccountStatus.CONNECTED.value:
                errors.append({"social_account_id": item.social_account_id, "code": "ACCOUNT_NOT_CONNECTED", "message": "The account requires reauthorization."})
                continue
            metadata = {**SettingsService().defaults_for(user.id, account.platform), **item.platform_metadata}
            target = PublicationTarget(
                social_account=account,
                platform=account.platform,
                media_file=media,
                status=PublicationStatus.PENDING.value,
                caption=item.caption if item.caption is not None else data.global_caption,
                title=item.title,
                description=item.description,
                hashtags=item.hashtags if item.hashtags is not None else data.hashtags,
                platform_metadata=metadata,
            )
            try:
                load_connectors().get(account.platform).validate_publication(target, media)
            except AppError as exc:
                errors.append(
                    {
                        "social_account_id": account.id,
                        "platform": account.platform,
                        "code": exc.code,
                        "message": exc.message,
                        "details": exc.details,
                    }
                )
            prepared.append(target)
        return prepared, errors

    def validate(self, user: User, data: PublicationCreateSchema) -> dict:
        prepared, errors = self._prepare(user, data)
        # Not flushed yet, so the foreign key column is still empty: use the relationship.
        by_account = {target.social_account.id: target for target in prepared}
        results = []
        for item in data.targets:
            error = next((error for error in errors if error["social_account_id"] == item.social_account_id), None)
            target = by_account.get(item.social_account_id)
            results.append(
                {
                    "social_account_id": item.social_account_id,
                    "platform": target.platform if target else None,
                    "valid": error is None,
                    "errors": [error] if error else [],
                }
            )
        return {"valid": not errors, "targets": results}

    @staticmethod
    def _fingerprint(data: PublicationCreateSchema) -> str:
        canonical = json.dumps(data.model_dump(mode="json", exclude_none=True), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def create(self, user: User, data: PublicationCreateSchema, idempotency_key: str) -> tuple[Publication, bool]:
        from app.repositories.publication import PublicationRepository

        key = self.validate_key(idempotency_key)
        fingerprint = self._fingerprint(data)
        existing = PublicationRepository().by_idempotency_key(user.id, key)
        if existing:
            if existing.request_fingerprint != fingerprint:
                raise ConflictError("This idempotency key was already used with different content.", code="IDEMPOTENCY_KEY_REUSED")
            return existing, False
        if data.scheduled_at and data.scheduled_at <= utc_now():
            raise ValidationError("The scheduled time must be in the future.", code="SCHEDULE_IN_PAST")
        prepared, errors = self._prepare(user, data)
        if errors:
            raise ValidationError("One or more publication targets are invalid.", details={"targets": errors})
        publication = Publication(
            user_id=user.id,
            project_id=data.project_id,
            scheduled_at=data.scheduled_at,
            idempotency_key=key,
            request_fingerprint=fingerprint,
            global_caption=data.global_caption,
            hashtags=data.hashtags,
            status=PublicationStatus.PENDING.value,
            targets=prepared,
        )
        for target in prepared:
            target.publication = publication
            # The worker ignores a target until this time.
            target.next_retry_at = data.scheduled_at
        db.session.add(publication)
        log_event(publication, "publication.created", "Publication created and queued.", details={"target_count": len(prepared)})
        audit("publication.create", "publication", user_id=user.id, resource_id=publication.id, details={"target_count": len(prepared)})
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
            # A concurrent request may have committed the same key.
            existing = PublicationRepository().by_idempotency_key(user.id, key)
            if existing and existing.request_fingerprint == fingerprint:
                return existing, False
            raise
        return publication, True

    def retry_target(self, user_id: str, publication_id: str, target_id: str) -> PublicationTarget:
        publication = self._owned(user_id, publication_id)
        target = next((item for item in publication.targets if item.id == target_id), None)
        if not target:
            raise NotFoundError("Publication target not found.")
        if target.status == PublicationStatus.PUBLISHED.value:
            raise ConflictError("A published target cannot be published again.", code="TARGET_ALREADY_PUBLISHED")
        if target.status != PublicationStatus.FAILED.value:
            raise ConflictError("Only a failed target can be retried manually.", code="TARGET_NOT_RETRYABLE")
        target.status = PublicationStatus.PENDING.value
        target.attempt_count = 0
        target.retry_count = 0
        target.max_attempts = 4
        target.remote_post_id = None
        target.remote_upload_id = None
        target.upload_session_encrypted = None
        target.remote_status = None
        target.last_error_code = None
        target.last_error_message = None
        target.next_retry_at = None
        target.completed_at = None
        target.published_at = None
        target.started_at = None
        target.lock_owner = None
        target.locked_at = None
        for key in ("uploaded_bytes", "upload_complete", "file_size", "child_container_ids", "container_status", "post_requested", "uploaded_bytes"):
            (target.platform_metadata or {}).pop(key, None)
        target.platform_metadata = dict(target.platform_metadata or {})
        publication.status = PublicationStatus.PENDING.value
        publication.completed_at = None
        log_event(publication, "target.retry.manual", "Failed target manually queued for a new attempt.", target=target)
        db.session.commit()
        return target

    def cancel(self, user_id: str, publication_id: str) -> Publication:
        publication = self._owned(user_id, publication_id)
        cancelled = 0
        stale = utc_now() - timedelta(minutes=5)
        for target in publication.targets:
            if target.status in {PublicationStatus.PENDING.value, PublicationStatus.RETRY_PENDING.value} and (not target.locked_at or target.locked_at <= stale):
                transition(target, PublicationStatus.CANCELLED, "Queued target cancelled by the user.")
                target.lock_owner = None
                target.locked_at = None
                target.next_retry_at = None
                cancelled += 1
        if not cancelled and publication.status not in {PublicationStatus.PUBLISHED.value, PublicationStatus.FAILED.value, PublicationStatus.CANCELLED.value}:
            raise ConflictError("No queued target can be cancelled; remote operations may already be in progress.", code="PUBLICATION_NOT_CANCELLABLE")
        recalculate(publication)
        audit("publication.cancel", "publication", user_id=user_id, resource_id=publication.id, details={"cancelled_targets": cancelled})
        db.session.commit()
        return publication

    @staticmethod
    def _owned(user_id: str, publication_id: str) -> Publication:
        from app.repositories.publication import PublicationRepository

        publication = PublicationRepository().owned(user_id, publication_id)
        if not publication:
            raise NotFoundError("Publication not found.")
        return publication
