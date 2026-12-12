from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.extensions import db
from app.models import (
    AccountStatus,
    MediaType,
    PublicationStatus,
    PublicationTarget,
    SocialAccount,
)
from app.models.mixins import utc_now
from app.platforms.base import ImagePublisher, PublicationFinalizer, TextPublisher, VideoPublisher
from app.platforms.base.models import PublishResult, RemoteStatus
from app.platforms.registry import load_connectors
from app.repositories.publication import PublicationRepository
from app.services.publication_state import log_event, recalculate, transition
from app.services.retry_policy import RetryPolicy
from app.utils.errors import AppError, ExternalAPIError, UnsupportedOperationError


class PublicationOrchestrator:
    def __init__(self, repository: PublicationRepository | None = None, retry_policy: RetryPolicy | None = None) -> None:
        self.repository = repository or PublicationRepository()
        self.retry_policy = retry_policy or RetryPolicy()

    def process_batch(self, *, limit: int = 20, publication_id: str | None = None) -> int:
        processed = 0
        for _ in range(limit):
            if not self.process_next(publication_id=publication_id):
                break
            processed += 1
        return processed

    def process_next(self, *, publication_id: str | None = None) -> bool:
        claimed = self.repository.claim_next(publication_id)
        if not claimed:
            return False
        target, owner = claimed
        try:
            self._dispatch(target)
        except AppError as exc:
            self._handle_failure(target, exc)
        except Exception as exc:
            from flask import current_app

            current_app.logger.error("Publication worker failed for target %s: %s", target.id, type(exc).__name__)
            self._handle_failure(
                target,
                AppError("An unexpected publishing error occurred.", code="INTERNAL_PUBLISH_ERROR", status_code=500),
            )
        finally:
            self.repository.release(target, owner)
        return True

    def _dispatch(self, target: PublicationTarget) -> None:
        # Still UPLOADING with no remote id at claim time means a worker died during the call.
        if target.status == PublicationStatus.UPLOADING.value and not target.remote_post_id and not target.remote_upload_id and self._publishes_in_one_call(target):
            raise self._unknown_outcome()
        connector = load_connectors().get(target.platform)
        if target.status in {PublicationStatus.PENDING.value, PublicationStatus.RETRY_PENDING.value, PublicationStatus.VALIDATING.value}:
            self._publish(target, connector)
            return
        if target.status == PublicationStatus.UPLOADING.value and not (target.platform_metadata or {}).get("upload_complete") and not target.remote_post_id:
            self._publish(target, connector)
            return
        if target.status == PublicationStatus.PROCESSING.value and isinstance(connector, PublicationFinalizer):
            media = target.media_file
            result = connector.finalize_publication(target.social_account, target, media)
            self._apply_result(target, result)
            return
        self._poll(target, connector)

    def _publish(self, target: PublicationTarget, connector) -> None:
        previous_status = target.status
        transition(target, PublicationStatus.VALIDATING, "Validating target requirements.")
        if previous_status != PublicationStatus.VALIDATING.value:
            target.attempt_count += 1
        target.started_at = target.started_at or utc_now()
        recalculate(target.publication)
        db.session.commit()

        media = target.media_file
        connector.validate_publication(target, media)
        transition(target, PublicationStatus.UPLOADING, "Validation passed; starting official API publication.", details={"attempt": target.attempt_count})
        recalculate(target.publication)
        db.session.commit()

        if media is None:
            if not isinstance(connector, TextPublisher):
                raise UnsupportedOperationError(f"{target.platform} does not support text-only publication.")
            result = connector.publish_text(target.social_account, target)
        elif media.media_type == MediaType.IMAGE.value:
            if not isinstance(connector, ImagePublisher):
                raise UnsupportedOperationError(f"{target.platform} does not support image publication.")
            result = connector.publish_image(target.social_account, media, target)
        elif media.media_type == MediaType.VIDEO.value:
            if not isinstance(connector, VideoPublisher):
                raise UnsupportedOperationError(f"{target.platform} does not support video publication.")
            result = connector.publish_video(target.social_account, media, target)
        else:
            raise UnsupportedOperationError("The selected media type is not supported.")
        self._apply_result(target, result)

    def _poll(self, target: PublicationTarget, connector) -> None:
        result = connector.get_publication_status(target.social_account, target)
        self._apply_result(
            target,
            PublishResult(
                status=result.status,
                remote_post_id=result.remote_post_id,
                remote_status=result.remote_status,
                metadata=result.metadata,
            ),
        )

    def _apply_result(self, target: PublicationTarget, result: PublishResult) -> None:
        previous_remote_status = target.remote_status
        if result.remote_post_id:
            target.remote_post_id = result.remote_post_id
        if result.remote_upload_id:
            target.remote_upload_id = result.remote_upload_id
        if result.remote_status:
            target.remote_status = result.remote_status
        if result.metadata:
            public_metadata = {key: value for key, value in result.metadata.items() if key not in {"error_code", "error_message", "retryable"}}
            target.platform_metadata = {**(target.platform_metadata or {}), **public_metadata}
        if result.status != PublicationStatus.FAILED:
            target.retry_count = 0

        if result.status == PublicationStatus.PUBLISHED:
            target.next_retry_at = None
            target.last_error_code = None
            target.last_error_message = None
            transition(target, PublicationStatus.PUBLISHED, "Target published through the official API.", details={"remote_post_id": target.remote_post_id})
        elif result.status in {PublicationStatus.PROCESSING, PublicationStatus.UPLOADING}:
            if target.status != result.status.value:
                transition(target, result.status, "Remote platform is processing the publication.", details={"remote_status": target.remote_status})
            elif previous_remote_status != target.remote_status:
                log_event(target.publication, "target.remote_status.changed", "Remote processing status changed.", target=target, details={"remote_status": target.remote_status})
            target.next_retry_at = utc_now() + timedelta(seconds=self._poll_interval(target.platform))
        elif result.status == PublicationStatus.FAILED:
            metadata = result.metadata or {}
            self._handle_failure(
                target,
                AppError(
                    metadata.get("error_message") or f"Remote processing failed: {target.remote_status or 'unknown'}.",
                    code=metadata.get("error_code") or "REMOTE_PROCESSING_FAILED",
                    status_code=422,
                    retryable=bool(metadata.get("retryable")),
                ),
                reset_remote=True,
            )
            return
        else:
            raise AppError("The connector returned an invalid publication result.", code="INVALID_CONNECTOR_RESULT", status_code=500)
        recalculate(target.publication)
        db.session.commit()

    @staticmethod
    def _poll_interval(platform: str) -> int:
        return {"instagram": 60, "tiktok": 30, "youtube": 30, "facebook": 60}.get(platform, 60)

    @staticmethod
    def _publishes_in_one_call(target: PublicationTarget) -> bool:
        """True when repeating the request could create a second post."""
        if target.platform == "facebook":
            return True
        return target.platform == "tiktok" and target.media_file is not None and target.media_file.media_type == MediaType.IMAGE.value

    @staticmethod
    def _unknown_outcome() -> AppError:
        return AppError(
            "The platform did not confirm the publication. Check the page before retrying, to avoid a duplicate post.",
            code="PUBLICATION_OUTCOME_UNKNOWN",
            status_code=409,
        )

    def _handle_failure(self, target: PublicationTarget, error: AppError, *, reset_remote: bool = False) -> None:
        if error.code == "PLATFORM_TIMEOUT" and target.status == PublicationStatus.UPLOADING.value and self._publishes_in_one_call(target):
            error = self._unknown_outcome()
        target.retry_count += 1
        target.last_error_code = error.code
        target.last_error_message = error.message[:1000]
        if error.code in {"YOUTUBE_AUTH_EXPIRED", "TIKTOK_AUTH_EXPIRED", "REAUTHORIZATION_REQUIRED", "FACEBOOK_REAUTHORIZATION_REQUIRED"}:
            target.social_account.status = AccountStatus.EXPIRED.value
        can_retry = error.retryable and target.retry_count < target.max_attempts
        if reset_remote and target.attempt_count >= target.max_attempts:
            can_retry = False
        if can_retry and reset_remote:
            self._clear_remote_attempt(target)
        if can_retry:
            target.next_retry_at = self.retry_policy.next_at(target.retry_count, error.retry_after)
            transition(
                target,
                PublicationStatus.RETRY_PENDING,
                "A transient failure occurred; retry scheduled.",
                details={"error_code": error.code, "retry_count": target.retry_count, "retry_after": error.retry_after},
            )
        else:
            target.next_retry_at = None
            transition(
                target,
                PublicationStatus.FAILED,
                "Target failed." if not error.retryable else "Target exhausted its transient-error retry policy.",
                details={"error_code": error.code, "retryable": error.retryable, "retry_count": target.retry_count},
            )
        recalculate(target.publication)
        db.session.commit()

    @staticmethod
    def _clear_remote_attempt(target: PublicationTarget) -> None:
        target.remote_post_id = None
        target.remote_upload_id = None
        target.upload_session_encrypted = None
        target.remote_status = None
        metadata = dict(target.platform_metadata or {})
        for key in ("upload_complete", "uploaded_bytes", "file_size", "child_container_ids", "container_status", "post_requested"):
            metadata.pop(key, None)
        target.platform_metadata = metadata

    def recover_stale_locks(self) -> int:
        stale = utc_now() - timedelta(minutes=5)
        targets = db.session.scalars(
            select(PublicationTarget).where(
                PublicationTarget.locked_at.is_not(None),
                PublicationTarget.locked_at <= stale,
                PublicationTarget.status.in_([
                    PublicationStatus.VALIDATING.value,
                    PublicationStatus.UPLOADING.value,
                    PublicationStatus.PROCESSING.value,
                    PublicationStatus.RETRY_PENDING.value,
                    PublicationStatus.PENDING.value,
                ]),
            )
        ).all()
        for target in targets:
            log_event(
                target.publication,
                "worker.lock.recovered",
                "A stale worker lock was recovered after interruption.",
                target=target,
                level="WARNING",
            )
            target.locked_at = None
            target.lock_owner = None
        if targets:
            db.session.commit()
        return len(targets)
