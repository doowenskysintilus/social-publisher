from __future__ import annotations

from app.extensions import db

from .enums import PublicationStatus
from .mixins import UTCDateTime, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin

STATUS_CHECK = "status IN ('PENDING','VALIDATING','UPLOADING','PROCESSING','PUBLISHED','FAILED','RETRY_PENDING','CANCELLED')"


class Publication(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, db.Model):
    __tablename__ = "publications"
    __table_args__ = (
        db.UniqueConstraint("user_id", "idempotency_key", name="uq_publication_user_idempotency"),
        db.CheckConstraint(STATUS_CHECK, name="publication_status"),
        db.Index("ix_publications_user_created", "user_id", "created_at"),
        db.Index("ix_publications_status_updated", "status", "updated_at"),
    )

    user_id = db.Column(db.String(36), db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    project_id = db.Column(db.String(36), db.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    idempotency_key = db.Column(db.String(128), nullable=False)
    request_fingerprint = db.Column(db.String(64), nullable=False)
    global_caption = db.Column(db.Text, nullable=False, default="")
    hashtags = db.Column(db.JSON, nullable=False, default=list)
    status = db.Column(db.String(32), nullable=False, default=PublicationStatus.PENDING.value)
    scheduled_at = db.Column(UTCDateTime, nullable=True)
    completed_at = db.Column(UTCDateTime, nullable=True)

    user = db.relationship("User", back_populates="publications")
    targets = db.relationship("PublicationTarget", back_populates="publication", cascade="all, delete-orphan")
    logs = db.relationship("PublicationLog", back_populates="publication", cascade="all, delete-orphan")

    def to_dict(self, include_targets: bool = True) -> dict:
        data = {
            "id": self.id,
            "project_id": self.project_id,
            "idempotency_key": self.idempotency_key,
            "global_caption": self.global_caption,
            "hashtags": self.hashtags or [],
            "status": self.status,
            "scheduled_at": self.scheduled_at.isoformat() if self.scheduled_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_targets:
            data["targets"] = [target.to_dict() for target in self.targets]
        return data


class PublicationTarget(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "publication_targets"
    __table_args__ = (
        db.UniqueConstraint("publication_id", "social_account_id", name="uq_target_publication_account"),
        db.CheckConstraint(STATUS_CHECK, name="publication_target_status"),
        db.CheckConstraint("platform IN ('tiktok','instagram','facebook','youtube','linkedin')", name="target_platform"),
        db.Index("ix_targets_status_retry", "status", "next_retry_at"),
        db.Index("ix_targets_account_created", "social_account_id", "created_at"),
        db.Index("ix_targets_remote_post", "platform", "remote_post_id"),
    )

    publication_id = db.Column(db.String(36), db.ForeignKey("publications.id", ondelete="CASCADE"), nullable=False)
    social_account_id = db.Column(db.String(36), db.ForeignKey("social_accounts.id"), nullable=False)
    media_file_id = db.Column(db.String(36), db.ForeignKey("media_files.id"), nullable=True)
    platform = db.Column(db.String(32), nullable=False)
    status = db.Column(db.String(32), nullable=False, default=PublicationStatus.PENDING.value)
    caption = db.Column(db.Text, nullable=False, default="")
    title = db.Column(db.String(500), nullable=True)
    description = db.Column(db.Text, nullable=True)
    hashtags = db.Column(db.JSON, nullable=False, default=list)
    platform_metadata = db.Column(db.JSON, nullable=False, default=dict)
    remote_post_id = db.Column(db.String(512), nullable=True)
    remote_upload_id = db.Column(db.String(2048), nullable=True)
    upload_session_encrypted = db.Column(db.Text, nullable=True)
    remote_status = db.Column(db.String(100), nullable=True)
    attempt_count = db.Column(db.Integer, nullable=False, default=0)
    max_attempts = db.Column(db.Integer, nullable=False, default=4)
    retry_count = db.Column(db.Integer, nullable=False, default=0)
    locked_at = db.Column(UTCDateTime, nullable=True)
    lock_owner = db.Column(db.String(36), nullable=True)
    next_retry_at = db.Column(UTCDateTime, nullable=True)
    last_error_code = db.Column(db.String(100), nullable=True)
    last_error_message = db.Column(db.String(1000), nullable=True)
    retry_after = db.Column(db.Integer, nullable=True)
    started_at = db.Column(UTCDateTime, nullable=True)
    published_at = db.Column(UTCDateTime, nullable=True)
    completed_at = db.Column(UTCDateTime, nullable=True)
    lock_version = db.Column(db.Integer, nullable=False, default=0)

    publication = db.relationship("Publication", back_populates="targets")
    social_account = db.relationship("SocialAccount", back_populates="publication_targets")
    media_file = db.relationship("MediaFile")
    logs = db.relationship("PublicationLog", back_populates="target", cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "publication_id": self.publication_id,
            "social_account_id": self.social_account_id,
            "account": self.social_account.to_dict() if self.social_account else None,
            "media_file_id": self.media_file_id,
            "platform": self.platform,
            "status": self.status,
            "caption": self.caption,
            "title": self.title,
            "description": self.description,
            "hashtags": self.hashtags or [],
            "platform_metadata": self.platform_metadata or {},
            "remote_post_id": self.remote_post_id,
            "remote_status": self.remote_status,
            "attempt_count": self.attempt_count,
            "max_attempts": self.max_attempts,
            "next_retry_at": self.next_retry_at.isoformat() if self.next_retry_at else None,
            "last_error_code": self.last_error_code,
            "last_error_message": self.last_error_message,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class PublicationLog(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "publication_logs"
    __table_args__ = (
        db.Index("ix_publication_logs_publication_created", "publication_id", "created_at"),
        db.Index("ix_publication_logs_target_created", "target_id", "created_at"),
    )

    publication_id = db.Column(db.String(36), db.ForeignKey("publications.id", ondelete="CASCADE"), nullable=False)
    target_id = db.Column(db.String(36), db.ForeignKey("publication_targets.id", ondelete="CASCADE"), nullable=True)
    level = db.Column(db.String(16), nullable=False, default="INFO")
    event = db.Column(db.String(100), nullable=False)
    message = db.Column(db.String(1000), nullable=False)
    details = db.Column(db.JSON, nullable=False, default=dict)

    publication = db.relationship("Publication", back_populates="logs")
    target = db.relationship("PublicationTarget", back_populates="logs")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "publication_id": self.publication_id,
            "target_id": self.target_id,
            "level": self.level,
            "event": self.event,
            "message": self.message,
            "details": self.details or {},
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
