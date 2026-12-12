from __future__ import annotations

import json

from flask import current_app
from sqlalchemy import select

from app.extensions import db
from app.models import Platform, PlatformSetting, User
from app.utils.errors import ValidationError

DEFAULTS = {
    "facebook": {},
    "instagram": {"media_type": "REELS", "is_ai_generated": False},
    "tiktok": {"privacy_level": "SELF_ONLY", "disable_duet": False, "disable_comment": False, "disable_stitch": False},
    "linkedin": {"visibility": "PUBLIC"},
    "youtube": {"privacyStatus": "private", "categoryId": "22", "madeForKids": False, "notifySubscribers": True},
}
ALLOWED_KEYS = {platform: set(values) for platform, values in DEFAULTS.items()}


class SettingsService:
    def list(self, user_id: str) -> list[dict]:
        stored = {item.platform: item for item in db.session.scalars(select(PlatformSetting).where(PlatformSetting.user_id == user_id)).all()}
        return [
            {
                "platform": platform.value,
                "settings": {**DEFAULTS[platform.value], **((stored.get(platform.value).settings or {}) if stored.get(platform.value) else {})},
                "configuration": self.configuration(platform.value),
            }
            for platform in Platform
        ]

    def defaults_for(self, user_id: str, platform: str) -> dict:
        item = db.session.scalar(select(PlatformSetting).where(PlatformSetting.user_id == user_id, PlatformSetting.platform == platform))
        return {**DEFAULTS[platform], **((item.settings or {}) if item else {})}

    def update(self, user_id: str, platform: str, settings: dict) -> PlatformSetting:
        if platform not in ALLOWED_KEYS:
            raise ValidationError("Unsupported platform.")
        unknown = set(settings) - ALLOWED_KEYS[platform]
        if unknown:
            raise ValidationError("Unsupported platform settings.", details={"fields": sorted(unknown)})
        if len(json.dumps(settings)) > 8192:
            raise ValidationError("Platform settings are too large.")
        self._validate_values(platform, settings)
        item = db.session.scalar(select(PlatformSetting).where(PlatformSetting.user_id == user_id, PlatformSetting.platform == platform))
        if item is None:
            item = PlatformSetting(user_id=user_id, platform=platform, settings={})
            db.session.add(item)
        item.settings = {**DEFAULTS[platform], **settings}
        db.session.commit()
        return item

    @staticmethod
    def _validate_values(platform: str, settings: dict) -> None:
        if platform == "youtube" and settings.get("privacyStatus", "private") not in {"private", "unlisted", "public"}:
            raise ValidationError("Invalid YouTube privacyStatus.")
        if platform == "youtube" and not str(settings.get("categoryId", "22")).isdigit():
            raise ValidationError("Invalid YouTube categoryId.")
        if platform == "tiktok" and settings.get("privacy_level", "SELF_ONLY") not in {"SELF_ONLY", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "PUBLIC_TO_EVERYONE"}:
            raise ValidationError("Invalid TikTok privacy level.")
        if platform == "instagram" and settings.get("media_type", "REELS") not in {"REELS", "VIDEO"}:
            raise ValidationError("Invalid Instagram video media_type.")
        if platform == "linkedin" and settings.get("visibility", "PUBLIC") not in {"PUBLIC", "CONNECTIONS"}:
            raise ValidationError("Invalid LinkedIn visibility.")
        for key, value in settings.items():
            if key in {"madeForKids", "notifySubscribers", "disable_duet", "disable_comment", "disable_stitch", "is_ai_generated"} and not isinstance(value, bool):
                raise ValidationError(f"{key} must be a boolean.")

    @staticmethod
    def configuration(platform: str) -> dict:
        configured = {
            "facebook": bool(current_app.config["META_APP_ID"] and current_app.config["META_APP_SECRET"] and current_app.config["META_GRAPH_API_VERSION"]),
            "instagram": bool(current_app.config["META_APP_ID"] and current_app.config["META_APP_SECRET"] and current_app.config["META_INSTAGRAM_CONFIG_ID"] and current_app.config["META_GRAPH_API_VERSION"]),
            "linkedin": bool(current_app.config["LINKEDIN_CLIENT_ID"] and current_app.config["LINKEDIN_CLIENT_SECRET"]),
            "youtube": bool(current_app.config["GOOGLE_CLIENT_ID"] and current_app.config["GOOGLE_CLIENT_SECRET"]),
            "tiktok": bool(current_app.config["TIKTOK_CLIENT_KEY"] and current_app.config["TIKTOK_CLIENT_SECRET"]),
        }[platform]
        return {
            "oauth_configured": configured,
            "public_https_media_configured": bool(current_app.config["MEDIA_PUBLIC_BASE_URL"]),
            "tiktok_audit_approved": current_app.config["TIKTOK_AUDIT_APPROVED"] if platform == "tiktok" else None,
        }
