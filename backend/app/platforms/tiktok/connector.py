from __future__ import annotations

from urllib.parse import urlencode, urlparse

from flask import current_app

from app.extensions import db
from app.models import MediaFile, MediaType, PublicationStatus, PublicationTarget, SocialAccount, User
from app.platforms.base import AccountInfo, BasePlatformConnector, ConnectedAccount, PublishResult, RemoteStatus, TokenBundle
from app.platforms.base.errors import retry_after
from app.platforms.base.utils import caption_with_hashtags, expiry_from, local_media_path
from app.security.encryption import TokenCipher
from app.services.credential_service import CredentialService
from app.services.media_delivery_service import MediaDeliveryService
from app.utils.errors import AuthenticationError, AuthorizationError, ConfigurationError, ExternalAPIError, ValidationError


class TikTokConnector(BasePlatformConnector):
    platform = "tiktok"
    supported_media = frozenset({MediaType.IMAGE.value, MediaType.VIDEO.value})
    api_base = "https://open.tiktokapis.com"
    chunk_size = 16 * 1024 * 1024

    def __init__(self, http=None) -> None:
        super().__init__(http)
        self.credentials = CredentialService()
        self.cipher = TokenCipher()

    def _config(self, *names: str) -> list[str]:
        values = [current_app.config.get(name, "") for name in names]
        if not all(values):
            raise ConfigurationError(f"TikTok OAuth is not configured: {', '.join(names)} are required.")
        return values

    def _check(self, response, *, allowed: tuple[int, ...] = (200,)):
        payload = self.http.json(response) if response.content else {}
        if response.status_code in allowed:
            error = payload.get("error") or {}
            code = error.get("code") if isinstance(error, dict) else None
            if not code or code == "ok":
                return payload
        else:
            error = payload.get("error") or {}
            code = error.get("code") if isinstance(error, dict) else payload.get("error")
        code = str(code or f"http_{response.status_code}")
        if response.status_code == 401 or code in {"access_token_invalid", "invalid_token"}:
            raise AuthenticationError("The TikTok access token is invalid or expired.", code="TIKTOK_AUTH_EXPIRED")
        if code == "scope_not_authorized" or response.status_code == 403 and code != "upload_url_expired":
            raise AuthorizationError(
                f"TikTok rejected authorization or URL ownership: {code}.",
                code=f"TIKTOK_{code.upper()}",
            )
        if response.status_code == 429 or code == "rate_limit_exceeded":
            raise ExternalAPIError(
                "TikTok API rate limit reached.",
                code="TIKTOK_RATE_LIMITED",
                status_code=429,
                retryable=True,
                retry_after=retry_after(response) or 60,
            )
        if response.status_code >= 500 or code in {"internal", "internal_error"}:
            raise ExternalAPIError(
                "TikTok is temporarily unavailable.",
                code="TIKTOK_TRANSIENT_ERROR",
                status_code=502,
                retryable=True,
                retry_after=retry_after(response),
            )
        raise ValidationError(
            f"TikTok rejected the request: {code}.",
            code=f"TIKTOK_{code.upper()}",
            details={"platform_code": code},
        )

    def build_authorization_url(self, user: User, redirect_uri: str, *, state: str, code_challenge: str | None = None) -> str:
        client_key, _ = self._config("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET")
        query = urlencode(
            {
                "client_key": client_key,
                "response_type": "code",
                "scope": "user.info.basic,video.publish",
                "redirect_uri": redirect_uri,
                "state": state,
                "disable_auto_auth": 1,
            }
        )
        return f"https://www.tiktok.com/v2/auth/authorize/?{query}"

    def _token_request(self, data: dict) -> dict:
        response = self.http.request(
            "POST",
            f"{self.api_base}/v2/oauth/token/",
            headers={"Content-Type": "application/x-www-form-urlencoded", "Cache-Control": "no-cache"},
            data=data,
        )
        payload = self.http.json(response)
        if response.status_code != 200 or not payload.get("access_token") or payload.get("error"):
            code = str(payload.get("error") or "TOKEN_EXCHANGE_FAILED")
            raise AuthenticationError(
                "TikTok OAuth token exchange failed. Reauthorization is required.",
                code=f"TIKTOK_{code.upper()}",
                status_code=401 if response.status_code == 401 else 400,
            )
        return payload

    def _creator_info(self, token: str) -> dict:
        payload = self._check(
            self.http.request(
                "POST",
                f"{self.api_base}/v2/post/publish/creator_info/query/",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
                json={},
            )
        )
        return payload.get("data") or {}

    def connect_account(self, user: User, code: str, redirect_uri: str, *, code_verifier: str | None = None) -> list[ConnectedAccount]:
        client_key, client_secret = self._config("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET")
        token_data = self._token_request(
            {
                "client_key": client_key,
                "client_secret": client_secret,
                "code": code,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
                **({"code_verifier": code_verifier} if code_verifier else {}),
            }
        )
        scopes = set((token_data.get("scope") or "").split(","))
        if "video.publish" not in scopes:
            raise AuthorizationError("TikTok video.publish scope was not granted.", code="TIKTOK_SCOPES_MISSING")
        token = token_data["access_token"]
        creator = self._creator_info(token)
        open_id = token_data.get("open_id")
        if not open_id:
            raise ValidationError("TikTok did not return an open_id.", code="TIKTOK_ACCOUNT_MISSING")
        return [
            ConnectedAccount(
                info=AccountInfo(
                    platform_account_id=open_id,
                    display_name=creator.get("creator_nickname") or creator.get("creator_username") or "TikTok Creator",
                    username=creator.get("creator_username"),
                    avatar_url=creator.get("creator_avatar_url"),
                    data={
                        "privacy_level_options": creator.get("privacy_level_options") or [],
                        "max_video_post_duration_sec": creator.get("max_video_post_duration_sec"),
                        "comment_disabled": creator.get("comment_disabled"),
                        "duet_disabled": creator.get("duet_disabled"),
                        "stitch_disabled": creator.get("stitch_disabled"),
                    },
                ),
                tokens=TokenBundle(
                    access_token=token,
                    refresh_token=token_data.get("refresh_token"),
                    expires_at=expiry_from(token_data.get("expires_in")),
                    refresh_expires_at=expiry_from(token_data.get("refresh_expires_in")),
                    scopes=sorted(scopes),
                ),
            )
        ]

    def refresh_token(self, account: SocialAccount) -> None:
        client_key, client_secret = self._config("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET")
        payload = self._token_request(
            {
                "client_key": client_key,
                "client_secret": client_secret,
                "grant_type": "refresh_token",
                "refresh_token": self.credentials.get_refresh_token(account),
            }
        )
        self.credentials.save_tokens(
            account,
            TokenBundle(
                access_token=payload["access_token"],
                refresh_token=payload.get("refresh_token"),
                expires_at=expiry_from(payload.get("expires_in")),
                refresh_expires_at=expiry_from(payload.get("refresh_expires_in")),
                scopes=(payload.get("scope") or "").split(","),
            ),
        )

    def get_account_info(self, account: SocialAccount) -> dict:
        token = self.credentials.get_valid_access_token(account)
        creator = self._creator_info(token)
        user_payload = self._check(
            self.http.request(
                "GET",
                f"{self.api_base}/v2/user/info/",
                headers={"Authorization": f"Bearer {token}"},
                params={"fields": "open_id,display_name,avatar_url,username"},
            )
        )
        return {"creator": creator, "user": user_payload.get("data", {}).get("user", {})}

    def validate_media(self, media: MediaFile, target: PublicationTarget | None = None) -> None:
        metadata = media.media_metadata or {}
        if media.media_type == MediaType.VIDEO.value:
            if media.mime_type not in {"video/mp4", "video/webm", "video/quicktime"}:
                raise ValidationError("TikTok supports MP4, WebM, and MOV videos.")
            if media.byte_size > 4 * 1024 * 1024 * 1024:
                raise ValidationError("TikTok videos cannot exceed 4 GB.")
            if media.duration_ms and media.duration_ms > 600_000:
                raise ValidationError("TikTok direct-post videos cannot exceed 10 minutes.")
            if media.width and media.height and not (360 <= media.width <= 4096 and 360 <= media.height <= 4096):
                raise ValidationError("TikTok video width and height must each be between 360 and 4096 pixels.")
            fps = metadata.get("frame_rate")
            if fps is not None and not 23 <= float(fps) <= 60:
                raise ValidationError("TikTok video frame rate must be between 23 and 60 FPS.")
            codec = metadata.get("codec_name")
            if codec and codec not in {"h264", "hevc", "vp8", "vp9"}:
                raise ValidationError("TikTok supports H.264, H.265, VP8, and VP9 video codecs.")
        elif media.media_type == MediaType.IMAGE.value:
            if media.mime_type not in {"image/jpeg", "image/webp"}:
                raise ValidationError("TikTok photo publishing supports JPEG and WebP images.")
            if media.byte_size > 20 * 1024 * 1024:
                raise ValidationError("Each TikTok photo cannot exceed 20 MB.")
            if media.width and media.height and media.width * media.height > 1920 * 1080:
                raise ValidationError("TikTok photos cannot exceed 1080p resolution.")
        else:
            raise ValidationError("Unsupported media type for TikTok.")

    def validate_publication(self, target: PublicationTarget, media: MediaFile | None) -> None:
        if media is None:
            raise ValidationError("TikTok direct posting requires an image or video.")
        self.validate_media(media, target)
        metadata = target.platform_metadata or {}
        privacy = metadata.get("privacy_level", "SELF_ONLY")
        if privacy not in {"PUBLIC_TO_EVERYONE", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "SELF_ONLY"}:
            raise ValidationError("The selected TikTok privacy level is invalid.")
        if not current_app.config["TIKTOK_AUDIT_APPROVED"] and privacy != "SELF_ONLY":
            raise ValidationError(
                "TikTok requires SELF_ONLY until the Content Posting API client audit is approved.",
                code="TIKTOK_AUDIT_REQUIRED",
            )
        text = caption_with_hashtags(target.caption, target.hashtags or [])
        if len(text) > 2200:
            raise ValidationError("TikTok video captions cannot exceed 2200 characters.")
        if media.media_type == MediaType.IMAGE.value and len(target.title or "") > 90:
            raise ValidationError("TikTok photo titles cannot exceed 90 characters.")

    def _post_info(self, target: PublicationTarget, creator: dict, *, photo: bool = False) -> dict:
        metadata = target.platform_metadata or {}
        privacy = metadata.get("privacy_level", "SELF_ONLY")
        options = creator.get("privacy_level_options") or []
        if options and privacy not in options:
            raise ValidationError("The creator does not allow the selected TikTok privacy level.", code="TIKTOK_PRIVACY_NOT_ALLOWED")
        text = caption_with_hashtags(target.caption, target.hashtags or [])
        if photo:
            return {
                "title": target.title or text[:90],
                "description": text,
                "privacy_level": privacy,
                "disable_comment": bool(metadata.get("disable_comment", False)),
                "auto_add_music": bool(metadata.get("auto_add_music", False)),
            }
        return {
            "title": text,
            "privacy_level": privacy,
            "disable_duet": bool(metadata.get("disable_duet", False)),
            "disable_comment": bool(metadata.get("disable_comment", False)),
            "disable_stitch": bool(metadata.get("disable_stitch", False)),
            **({"video_cover_timestamp_ms": int(metadata["video_cover_timestamp_ms"])} if "video_cover_timestamp_ms" in metadata else {}),
        }

    @staticmethod
    def _chunk_ranges(size: int, chunk_size: int) -> list[tuple[int, int]]:
        if size <= 64 * 1024 * 1024:
            return [(0, size)]
        ranges = []
        offset = 0
        while offset < size:
            remaining = size - offset
            next_remaining = remaining - chunk_size
            length = remaining if 0 < next_remaining < 5 * 1024 * 1024 else min(chunk_size, remaining)
            ranges.append((offset, length))
            offset += length
        return ranges

    @staticmethod
    def _validate_upload_url(url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname or not (parsed.hostname == "tiktokapis.com" or parsed.hostname.endswith(".tiktokapis.com")):
            raise ExternalAPIError("TikTok returned an unsafe upload URL.", code="UNSAFE_UPLOAD_URI", status_code=502)

    def publish_video(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> PublishResult:
        self.validate_publication(target, media)
        path = local_media_path(media, current_app.config["STORAGE_ROOT"])
        size = path.stat().st_size
        metadata = target.platform_metadata or {}
        if metadata.get("upload_complete") and target.remote_upload_id:
            return PublishResult(PublicationStatus.PROCESSING, remote_upload_id=target.remote_upload_id, remote_status="PROCESSING_UPLOAD")
        token = self.credentials.get_valid_access_token(account)
        ranges = self._chunk_ranges(size, self.chunk_size)
        upload_url = self.cipher.decrypt(target.upload_session_encrypted) if target.upload_session_encrypted else None
        if not target.remote_upload_id or not upload_url:
            creator = self._creator_info(token)
            source_info = {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": size if len(ranges) == 1 else self.chunk_size,
                "total_chunk_count": len(ranges),
            }
            payload = self._check(
                self.http.request(
                    "POST",
                    f"{self.api_base}/v2/post/publish/video/init/",
                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
                    json={"post_info": self._post_info(target, creator), "source_info": source_info},
                )
            )
            data = payload.get("data") or {}
            publish_id = data.get("publish_id")
            upload_url = data.get("upload_url")
            if not publish_id or not upload_url:
                raise ExternalAPIError("TikTok did not return publish_id and upload_url.", code="INVALID_PLATFORM_RESPONSE", status_code=502)
            self._validate_upload_url(upload_url)
            target.remote_upload_id = publish_id
            target.upload_session_encrypted = self.cipher.encrypt(upload_url)
            target.platform_metadata = {**metadata, "file_size": size, "uploaded_bytes": 0, "upload_complete": False}
            db.session.commit()
        else:
            self._validate_upload_url(upload_url)

        offset = int((target.platform_metadata or {}).get("uploaded_bytes", 0))
        with path.open("rb") as stream:
            for start, length in ranges:
                if start + length <= offset:
                    continue
                if start != offset:
                    offset = start
                stream.seek(offset)
                chunk = stream.read(length)
                end = offset + len(chunk) - 1
                response = self.http.request(
                    "PUT",
                    upload_url,
                    headers={
                        "Content-Type": media.mime_type,
                        "Content-Range": f"bytes {offset}-{end}/{size}",
                        "Content-Length": str(len(chunk)),
                    },
                    content=chunk,
                    timeout=max(current_app.config["HTTP_TIMEOUT_SECONDS"], 300),
                )
                if response.status_code == 416:
                    status = self.get_publication_status(account, target)
                    if status.status != PublicationStatus.FAILED:
                        target.upload_session_encrypted = None
                        target.platform_metadata = {**(target.platform_metadata or {}), "uploaded_bytes": size, "upload_complete": True}
                        db.session.commit()
                        return PublishResult(PublicationStatus.PROCESSING, remote_upload_id=target.remote_upload_id, remote_status="PROCESSING_UPLOAD")
                if response.status_code not in {201, 206}:
                    self._check(response, allowed=(201, 206))
                offset = end + 1
                target.platform_metadata = {**(target.platform_metadata or {}), "uploaded_bytes": offset}
                db.session.commit()
        target.upload_session_encrypted = None
        target.platform_metadata = {**(target.platform_metadata or {}), "uploaded_bytes": size, "upload_complete": True}
        db.session.commit()
        return PublishResult(PublicationStatus.PROCESSING, remote_upload_id=target.remote_upload_id, remote_status="PROCESSING_UPLOAD", metadata={"uploaded_bytes": size})

    def publish_image(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> PublishResult:
        self.validate_publication(target, media)
        if target.remote_upload_id:
            status = self.get_publication_status(account, target)
            return PublishResult(status.status, remote_post_id=status.remote_post_id, remote_upload_id=target.remote_upload_id, remote_status=status.remote_status, metadata=status.metadata)
        token = self.credentials.get_valid_access_token(account)
        creator = self._creator_info(token)
        image_url = MediaDeliveryService().public_url(media)
        payload = self._check(
            self.http.request(
                "POST",
                f"{self.api_base}/v2/post/publish/content/init/",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={
                    "post_info": self._post_info(target, creator, photo=True),
                    "source_info": {"source": "PULL_FROM_URL", "photo_cover_index": 0, "photo_images": [image_url]},
                    "post_mode": "DIRECT_POST",
                    "media_type": "PHOTO",
                },
            )
        )
        publish_id = (payload.get("data") or {}).get("publish_id")
        if not publish_id:
            raise ExternalAPIError("TikTok did not return a photo publish_id.", code="INVALID_PLATFORM_RESPONSE", status_code=502)
        target.remote_upload_id = publish_id
        target.platform_metadata = {**(target.platform_metadata or {}), "upload_complete": True, "delivery": "VERIFIED_HTTPS_URL"}
        db.session.commit()
        return PublishResult(PublicationStatus.PROCESSING, remote_upload_id=publish_id, remote_status="PROCESSING_DOWNLOAD")

    def get_publication_status(self, account: SocialAccount, target: PublicationTarget) -> RemoteStatus:
        publish_id = target.remote_upload_id
        if not publish_id:
            raise ValidationError("No TikTok publish_id is available.", code="TIKTOK_PUBLISH_ID_MISSING")
        token = self.credentials.get_valid_access_token(account)
        payload = self._check(
            self.http.request(
                "POST",
                f"{self.api_base}/v2/post/publish/status/fetch/",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
                json={"publish_id": publish_id},
                timeout=min(current_app.config["HTTP_TIMEOUT_SECONDS"], 30),
            )
        )
        data = payload.get("data") or {}
        remote_status = data.get("status") or "PROCESSING_UPLOAD"
        post_ids = data.get("publicaly_available_post_id") or []
        public_id = str(post_ids[0]) if post_ids else None
        if remote_status == "PUBLISH_COMPLETE":
            return RemoteStatus(PublicationStatus.PUBLISHED, remote_status, public_id, {"public_post_ids": post_ids})
        if remote_status == "FAILED":
            reason = data.get("fail_reason") or "unknown"
            return RemoteStatus(
                PublicationStatus.FAILED,
                reason,
                public_id,
                {
                    "error_code": f"TIKTOK_{reason.upper()}",
                    "retryable": reason in {"internal", "video_pull_failed", "photo_pull_failed"},
                },
            )
        return RemoteStatus(
            PublicationStatus.UPLOADING if remote_status == "PROCESSING_UPLOAD" else PublicationStatus.PROCESSING,
            remote_status,
            public_id,
            {"uploaded_bytes": data.get("uploaded_bytes"), "downloaded_bytes": data.get("downloaded_bytes")},
        )
