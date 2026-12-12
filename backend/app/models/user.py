from __future__ import annotations

from app.extensions import db

from .mixins import UTCDateTime, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class User(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, db.Model):
    __tablename__ = "users"

    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    display_name = db.Column(db.String(100), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    last_login_at = db.Column(UTCDateTime, nullable=True)

    social_accounts = db.relationship("SocialAccount", back_populates="user", lazy="dynamic")
    media_files = db.relationship("MediaFile", back_populates="user", lazy="dynamic")
    publications = db.relationship("Publication", back_populates="user", lazy="dynamic")

    def mark_login(self) -> None:
        self.last_login_at = utc_now()

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "email": self.email,
            "display_name": self.display_name,
            "is_active": self.is_active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_login_at": self.last_login_at.isoformat() if self.last_login_at else None,
        }
