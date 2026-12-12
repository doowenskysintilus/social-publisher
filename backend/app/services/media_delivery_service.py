from __future__ import annotations

from urllib.parse import urlparse

from flask import current_app
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy import select

from app.extensions import db
from app.models import MediaFile, MediaStatus
from app.utils.errors import ConfigurationError, NotFoundError


class MediaDeliveryService:
    """Issues short-lived, signed HTTPS URLs without moving the original file."""

    def _serializer(self) -> URLSafeTimedSerializer:
        secret = current_app.config.get("MEDIA_URL_SIGNING_KEY") or current_app.config["SECRET_KEY"]
        return URLSafeTimedSerializer(secret_key=secret, salt="social-publisher.public-media.v1")

    def public_url(self, media: MediaFile) -> str:
        base = current_app.config.get("MEDIA_PUBLIC_BASE_URL", "")
        parsed = urlparse(base)
        if parsed.scheme != "https" or not parsed.hostname or parsed.hostname in {"localhost", "127.0.0.1", "::1"}:
            raise ConfigurationError(
                "This platform requires MEDIA_PUBLIC_BASE_URL to be a publicly accessible HTTPS backend origin."
            )
        token = self._serializer().dumps({"media_id": media.id, "checksum": media.checksum_sha256[:16]})
        return f"{base}/api/v1/public/media/{token}"

    def resolve(self, token: str, *, max_age_seconds: int = 3600) -> MediaFile:
        try:
            payload = self._serializer().loads(token, max_age=max_age_seconds)
        except (BadSignature, SignatureExpired) as exc:
            raise NotFoundError("The temporary media link is invalid or expired.", code="MEDIA_LINK_EXPIRED") from exc
        media = db.session.scalar(
            select(MediaFile).where(
                MediaFile.id == payload.get("media_id"),
                MediaFile.status == MediaStatus.READY.value,
                MediaFile.deleted_at.is_(None),
            )
        )
        if not media or media.checksum_sha256[:16] != payload.get("checksum"):
            raise NotFoundError("The temporary media link is invalid or expired.", code="MEDIA_LINK_EXPIRED")
        return media
