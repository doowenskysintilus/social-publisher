from __future__ import annotations

from app.extensions import db

from .enums import AccountStatus
from .mixins import UTCDateTime, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class SocialAccount(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, db.Model):
    __tablename__ = "social_accounts"
    __table_args__ = (
        db.UniqueConstraint("user_id", "platform", "platform_account_id", name="uq_social_account_identity"),
        db.CheckConstraint(
            "platform IN ('tiktok','instagram','facebook','youtube','linkedin')",
            name="social_account_platform",
        ),
        db.CheckConstraint(
            "status IN ('PENDING','CONNECTED','EXPIRED','REVOKED','ERROR')",
            name="social_account_status",
        ),
        db.Index("ix_social_accounts_user_status", "user_id", "status"),
    )

    user_id = db.Column(db.String(36), db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    platform = db.Column(db.String(32), nullable=False)
    platform_account_id = db.Column(db.String(255), nullable=False)
    display_name = db.Column(db.String(255), nullable=False)
    username = db.Column(db.String(255), nullable=True)
    avatar_url = db.Column(db.String(2048), nullable=True)
    status = db.Column(db.String(32), nullable=False, default=AccountStatus.PENDING.value)
    scopes = db.Column(db.JSON, nullable=False, default=list)
    account_data = db.Column(db.JSON, nullable=False, default=dict)
    connected_at = db.Column(UTCDateTime, nullable=True)
    disconnected_at = db.Column(UTCDateTime, nullable=True)
    last_refreshed_at = db.Column(UTCDateTime, nullable=True)
    last_error = db.Column(db.String(500), nullable=True)

    user = db.relationship("User", back_populates="social_accounts")
    credential = db.relationship(
        "OAuthCredential",
        back_populates="social_account",
        uselist=False,
        cascade="all, delete-orphan",
    )
    publication_targets = db.relationship("PublicationTarget", back_populates="social_account")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "platform": self.platform,
            "platform_account_id": self.platform_account_id,
            "display_name": self.display_name,
            "username": self.username,
            "avatar_url": self.avatar_url,
            "status": self.status,
            "scopes": self.scopes or [],
            "account_data": self.account_data or {},
            "connected_at": self.connected_at.isoformat() if self.connected_at else None,
            "last_refreshed_at": self.last_refreshed_at.isoformat() if self.last_refreshed_at else None,
            "last_error": self.last_error,
        }
