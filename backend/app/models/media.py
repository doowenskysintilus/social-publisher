from __future__ import annotations

from app.extensions import db

from .enums import MediaStatus
from .mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class MediaFile(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, db.Model):
    __tablename__ = "media_files"
    __table_args__ = (
        db.UniqueConstraint("user_id", "checksum_sha256", name="uq_media_user_checksum"),
        db.CheckConstraint("media_type IN ('IMAGE','VIDEO')", name="media_type"),
        db.CheckConstraint("status IN ('UPLOADING','PROCESSING','READY','FAILED')", name="media_status"),
        db.Index("ix_media_user_created", "user_id", "created_at"),
        db.Index("ix_media_user_type_status", "user_id", "media_type", "status"),
    )

    user_id = db.Column(db.String(36), db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    storage_key = db.Column(db.String(500), nullable=False, unique=True)
    thumbnail_key = db.Column(db.String(500), nullable=True)
    media_type = db.Column(db.String(16), nullable=False)
    status = db.Column(db.String(16), nullable=False, default=MediaStatus.UPLOADING.value)
    mime_type = db.Column(db.String(100), nullable=False)
    extension = db.Column(db.String(16), nullable=False)
    byte_size = db.Column(db.BigInteger, nullable=False)
    duration_ms = db.Column(db.Integer, nullable=True)
    width = db.Column(db.Integer, nullable=True)
    height = db.Column(db.Integer, nullable=True)
    checksum_sha256 = db.Column(db.String(64), nullable=False)
    media_metadata = db.Column(db.JSON, nullable=False, default=dict)
    processing_error = db.Column(db.String(500), nullable=True)

    user = db.relationship("User", back_populates="media_files")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "original_filename": self.original_filename,
            "media_type": self.media_type,
            "status": self.status,
            "mime_type": self.mime_type,
            "extension": self.extension,
            "byte_size": self.byte_size,
            "duration_ms": self.duration_ms,
            "width": self.width,
            "height": self.height,
            "checksum_sha256": self.checksum_sha256,
            "metadata": self.media_metadata or {},
            "thumbnail_url": f"/api/v1/media/{self.id}/thumbnail" if self.thumbnail_key else None,
            "url": f"/api/v1/media/{self.id}/content",
            "processing_error": self.processing_error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
