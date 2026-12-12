from __future__ import annotations

from app.extensions import db

from .mixins import TimestampMixin, UUIDPrimaryKeyMixin


class PlatformSetting(UUIDPrimaryKeyMixin, TimestampMixin, db.Model):
    __tablename__ = "platform_settings"
    __table_args__ = (
        db.UniqueConstraint("user_id", "platform", name="uq_platform_setting_user_platform"),
        db.CheckConstraint("platform IN ('tiktok','instagram','facebook','youtube','linkedin')", name="setting_platform"),
    )

    user_id = db.Column(db.String(36), db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    platform = db.Column(db.String(32), nullable=False)
    settings = db.Column(db.JSON, nullable=False, default=dict)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "platform": self.platform,
            "settings": self.settings or {},
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
