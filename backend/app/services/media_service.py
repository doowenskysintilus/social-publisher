from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from flask import current_app

from app.extensions import db
from app.models import MediaFile, MediaStatus, MediaType, PublicationStatus, PublicationTarget
from app.models.mixins import utc_now
from app.repositories.media import MediaRepository
from app.security.audit import audit
from app.security.files import ALLOWED_MEDIA, StoredUpload, move_to_storage, safe_storage_path, store_upload
from app.services.media_inspection_service import MediaInspectionService
from app.utils.errors import ConflictError, NotFoundError


class MediaService:
    def __init__(self, repository: MediaRepository | None = None, inspector: MediaInspectionService | None = None) -> None:
        self.repository = repository or MediaRepository()
        self.inspector = inspector or MediaInspectionService()

    def upload(self, user_id: str, file) -> tuple[MediaFile, bool]:
        upload = store_upload(file)
        existing = self.repository.by_checksum(user_id, upload.checksum)
        if existing and existing.deleted_at is None:
            upload.path.unlink(missing_ok=True)
            return existing, False
        media = existing or MediaFile(user_id=user_id)
        media.original_filename = upload.original_filename
        media.extension = upload.extension
        media.media_type = ALLOWED_MEDIA[upload.extension][0]
        media.mime_type = ALLOWED_MEDIA[upload.extension][1]
        media.byte_size = upload.byte_size
        media.checksum_sha256 = upload.checksum
        media.status = MediaStatus.PROCESSING.value
        media.deleted_at = None
        media.processing_error = None
        media.storage_key = f"media/{media.id or uuid4()}{upload.extension}"
        media.thumbnail_key = None
        db.session.add(media)
        thumbnail_path = None
        try:
            db.session.flush()
            media.storage_key = f"media/{media.id}{upload.extension}"
            thumbnail_path = Path(current_app.config["STORAGE_ROOT"], "thumbnails", f"{media.id}.jpg")
            if media.media_type == MediaType.IMAGE.value:
                metadata = self.inspector.inspect_image(upload.path, upload.extension)
                self.inspector.generate_image_thumbnail(upload.path, thumbnail_path)
            else:
                metadata = self.inspector.inspect_video(upload.path, upload.extension)
                self.inspector.generate_video_thumbnail(upload.path, thumbnail_path, metadata.get("duration_ms"))
            move_to_storage(upload, media.storage_key)
            media.thumbnail_key = f"thumbnails/{media.id}.jpg"
            media.width = metadata.get("width")
            media.height = metadata.get("height")
            media.duration_ms = metadata.get("duration_ms")
            media.media_metadata = metadata
            media.status = MediaStatus.READY.value
            audit("media.upload", "media_file", user_id=user_id, resource_id=media.id, details={"media_type": media.media_type, "byte_size": media.byte_size})
            db.session.commit()
            return media, True
        except Exception as exc:
            db.session.rollback()
            upload.path.unlink(missing_ok=True)
            if thumbnail_path:
                thumbnail_path.unlink(missing_ok=True)
            # Keep a recoverable FAILED record when the row was flushed.
            failed = self.repository.by_checksum(user_id, upload.checksum)
            if failed:
                failed.status = MediaStatus.FAILED.value
                failed.processing_error = "Media inspection or thumbnail generation failed."
                db.session.commit()
            raise

    def owned(self, user_id: str, media_id: str) -> MediaFile:
        media = self.repository.owned(user_id, media_id)
        if not media:
            raise NotFoundError("Media file not found.")
        return media

    def path(self, media: MediaFile, *, thumbnail: bool = False) -> Path:
        key = media.thumbnail_key if thumbnail else media.storage_key
        if not key:
            raise NotFoundError("Thumbnail not found." if thumbnail else "Media content not found.")
        path = safe_storage_path(key)
        if not path.is_file():
            raise NotFoundError("The requested local file is missing.", code="LOCAL_FILE_MISSING")
        return path

    def delete(self, user_id: str, media_id: str) -> dict:
        media = self.owned(user_id, media_id)
        warnings = []
        finished = [PublicationStatus.PUBLISHED.value, PublicationStatus.FAILED.value, PublicationStatus.CANCELLED.value]
        if db.session.query(PublicationTarget.id).filter(PublicationTarget.media_file_id == media.id, PublicationTarget.status.not_in(finished)).first():
            raise ConflictError("This file is used by a queued or scheduled publication.", code="MEDIA_IN_USE")
        media.deleted_at = utc_now()
        audit("media.delete", "media_file", user_id=user_id, resource_id=media.id)
        db.session.commit()
        for key in (media.storage_key, media.thumbnail_key):
            if not key:
                continue
            path = safe_storage_path(key)
            try:
                path.unlink(missing_ok=False)
            except FileNotFoundError:
                warnings.append("LOCAL_FILE_MISSING")
        return {"id": media.id, "deleted": True, "warnings": warnings}
