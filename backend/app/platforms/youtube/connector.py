from __future__ import annotations

from urllib.parse import parse_qs, urlencode, urlparse

from flask import current_app

from app.extensions import db
from app.models import MediaFile, MediaType, PublicationStatus, PublicationTarget, SocialAccount, User
from app.platforms.base import AccountInfo, BasePlatformConnector, ConnectedAccount, PublishResult, RemoteStatus, TokenBundle
from app.platforms.base.errors import retry_after
from app.platforms.base.utils import expiry_from, local_media_path
from app.security.encryption import TokenCipher
from app.services.credential_service import CredentialService
from app.utils.errors import AuthenticationError, ConfigurationError, ExternalAPIError, UnsupportedOperationError, ValidationError


class YouTubeConnector(BasePlatformConnector):
    platform = "youtube"
    supported_media = frozenset({MediaType.VIDEO.value})
    upload_scope = "https://www.googleapis.com/auth/youtube.upload"
    readonly_scope = "https://www.googleapis.com/auth/youtube.readonly"
    chunk_size = 8 * 1024 * 1024

    def __init__(self, http=None) -> None:
        super().__init__(http)
        self.credentials = CredentialService()
        self.cipher = TokenCipher()

    def _config(self, *names: str) -> list[str]:
        values = [current_app.config.get(name, "") for name in names]
        if not all(values):
            raise ConfigurationError(f"YouTube OAuth is not configured: {', '.join(names)} are required.")
        return values

    def build_authorization_url(self, user: User, redirect_uri: str, *, state: str, code_challenge: str | None = None) -> str:
        client_id, _ = self._config("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": f"{self.upload_scope} {self.readonly_scope}",
            "state": state,
            "access_type": "offline",
            "prompt": "consent",
            "include_granted_scopes": "true",
        }
        if code_challenge:
            params.update({"code_challenge": code_challenge, "code_challenge_method": "S256"})
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"

    def _check(self, response, *, allow: tuple[int, ...] = (200, 201)):
        payload = self.http.json(response) if response.content else {}
        if response.status_code in allow or response.status_code == 308:
            return payload
        reasons = []
        if isinstance(payload.get("error"), dict):
            reasons = [item.get("reason") for item in payload["error"].get("errors", []) if isinstance(item, dict)]
        reason = next((item for item in reasons if item), "")
        if any(value in {"quotaExceeded", "dailyLimitExceeded", "userRateLimitExceeded", "uploadLimitExceeded"} for value in reasons):
            raise ExternalAPIError(
                "YouTube rejected the request because an upload or API quota was exceeded.",
                code="YOUTUBE_QUOTA_EXCEEDED",
                status_code=429,
                retryable=False,
                details={"reasons": reasons},
            )
        if response.status_code == 429 or reason == "rateLimitExceeded" or response.status_code >= 500:
            raise ExternalAPIError(
                "YouTube is temporarily unable to process the request.",
                code="YOUTUBE_TRANSIENT_ERROR",
                status_code=502 if response.status_code >= 500 else 429,
                retryable=True,
                retry_after=retry_after(response),
            )
        if response.status_code == 401:
            raise AuthenticationError("The YouTube access token is invalid or expired.", code="YOUTUBE_AUTH_EXPIRED")
        if response.status_code == 404:
            raise ExternalAPIError("The YouTube resource or upload session was not found.", code="YOUTUBE_NOT_FOUND", status_code=404)
        raise ValidationError(
            f"YouTube rejected the request (HTTP {response.status_code}).",
            code="YOUTUBE_REQUEST_REJECTED",
            details={"reasons": reasons},
        )

    def connect_account(self, user: User, code: str, redirect_uri: str, *, code_verifier: str | None = None) -> list[ConnectedAccount]:
        client_id, client_secret = self._config("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
        data = {
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": redirect_uri,
        }
        if code_verifier:
            data["code_verifier"] = code_verifier
        response = self.http.request("POST", "https://oauth2.googleapis.com/token", data=data)
        token_data = self._check(response)
        token = token_data.get("access_token")
        if not token:
            raise AuthenticationError("Google did not return an access token.", code="YOUTUBE_TOKEN_MISSING")
        granted = set((token_data.get("scope") or "").split())
        if self.upload_scope not in granted:
            raise AuthenticationError("The YouTube upload scope was not granted.", code="YOUTUBE_SCOPES_MISSING")
        channels = self._check(
            self.http.request(
                "GET",
                "https://www.googleapis.com/youtube/v3/channels",
                headers={"Authorization": f"Bearer {token}"},
                params={"part": "snippet,contentDetails", "mine": "true", "maxResults": 50},
            )
        )
        connections = []
        for channel in channels.get("items", []):
            snippet = channel.get("snippet") or {}
            thumbnails = snippet.get("thumbnails") or {}
            avatar = (thumbnails.get("high") or thumbnails.get("default") or {}).get("url")
            connections.append(
                ConnectedAccount(
                    info=AccountInfo(
                        platform_account_id=channel["id"],
                        display_name=snippet.get("title") or "YouTube Channel",
                        username=snippet.get("customUrl"),
                        avatar_url=avatar,
                        data={"description": snippet.get("description", "")[:1000]},
                    ),
                    tokens=TokenBundle(
                        access_token=token,
                        refresh_token=token_data.get("refresh_token"),
                        expires_at=expiry_from(token_data.get("expires_in")),
                        refresh_expires_at=expiry_from(token_data.get("refresh_token_expires_in")),
                        scopes=sorted(granted),
                    ),
                )
            )
        if not connections:
            raise ValidationError("No YouTube channel is associated with this Google account.", code="YOUTUBE_CHANNEL_MISSING")
        return connections

    def refresh_token(self, account: SocialAccount) -> None:
        client_id, client_secret = self._config("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
        response = self.http.request(
            "POST",
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": self.credentials.get_refresh_token(account),
                "grant_type": "refresh_token",
            },
        )
        payload = self._check(response)
        self.credentials.save_tokens(
            account,
            TokenBundle(
                access_token=payload["access_token"],
                refresh_token=payload.get("refresh_token"),
                expires_at=expiry_from(payload.get("expires_in")),
                refresh_expires_at=expiry_from(payload.get("refresh_token_expires_in")),
                scopes=(payload.get("scope") or " ".join(account.scopes or [])).split(),
            ),
        )

    def get_account_info(self, account: SocialAccount) -> dict:
        token = self.credentials.get_valid_access_token(account)
        return self._check(
            self.http.request(
                "GET",
                "https://www.googleapis.com/youtube/v3/channels",
                headers={"Authorization": f"Bearer {token}"},
                params={"part": "snippet,statistics", "id": account.platform_account_id},
            )
        )

    def validate_media(self, media: MediaFile, target: PublicationTarget | None = None) -> None:
        if media.media_type != MediaType.VIDEO.value:
            raise ValidationError("YouTube publishing supports videos only.")
        if not media.mime_type.startswith("video/"):
            raise ValidationError("YouTube requires a valid video MIME type.")

    def validate_publication(self, target: PublicationTarget, media: MediaFile | None) -> None:
        if media is None:
            raise ValidationError("A video is required for YouTube.")
        self.validate_media(media, target)
        metadata = target.platform_metadata or {}
        title = target.title or target.caption.strip()
        if not title or len(title) > 100:
            raise ValidationError("A YouTube title between 1 and 100 characters is required.")
        if target.description and len(target.description) > 5000:
            raise ValidationError("A YouTube description cannot exceed 5000 characters.")
        privacy = metadata.get("privacyStatus", "private")
        if privacy not in {"private", "unlisted", "public"}:
            raise ValidationError("YouTube privacyStatus must be private, unlisted, or public.")
        category = str(metadata.get("categoryId", "22"))
        if not category.isdigit():
            raise ValidationError("YouTube categoryId must be a numeric video category ID.")
        tags = target.hashtags or []
        if sum(len(tag) for tag in tags) + max(0, len(tags) - 1) > 500:
            raise ValidationError("YouTube tags cannot exceed 500 characters in total.")

    def _video_body(self, target: PublicationTarget, media: MediaFile) -> dict:
        metadata = target.platform_metadata or {}
        return {
            "snippet": {
                "title": target.title or target.caption.strip() or media.original_filename[:100],
                "description": target.description or target.caption or "",
                "tags": target.hashtags or [],
                "categoryId": str(metadata.get("categoryId", "22")),
            },
            "status": {
                "privacyStatus": metadata.get("privacyStatus", "private"),
                "selfDeclaredMadeForKids": bool(metadata.get("madeForKids", False)),
                **({"containsSyntheticMedia": bool(metadata["containsSyntheticMedia"])} if "containsSyntheticMedia" in metadata else {}),
            },
        }

    @staticmethod
    def _validate_session_url(url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in {"www.googleapis.com", "youtube.googleapis.com"}:
            raise ExternalAPIError("YouTube returned an unsafe resumable upload URI.", code="UNSAFE_UPLOAD_URI", status_code=502)

    def _persist_session(self, target: PublicationTarget, url: str, upload_id: str | None) -> None:
        target.upload_session_encrypted = self.cipher.encrypt(url)
        target.remote_upload_id = upload_id
        db.session.commit()

    def _session_url(self, target: PublicationTarget) -> str | None:
        return self.cipher.decrypt(target.upload_session_encrypted) if target.upload_session_encrypted else None

    def _completed_result(self, payload: dict, target: PublicationTarget) -> PublishResult:
        video_id = payload.get("id")
        if not video_id:
            raise ExternalAPIError("YouTube completed an upload without returning a video ID.", code="INVALID_PLATFORM_RESPONSE", status_code=502)
        target.remote_post_id = video_id
        target.upload_session_encrypted = None
        target.platform_metadata = {**(target.platform_metadata or {}), "uploaded_bytes": (target.platform_metadata or {}).get("file_size", 0), "upload_complete": True}
        db.session.commit()
        return PublishResult(PublicationStatus.PROCESSING, remote_post_id=video_id, remote_status="uploaded")

    def publish_video(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> PublishResult:
        self.validate_publication(target, media)
        token = self.credentials.get_valid_access_token(account)
        path = local_media_path(media, current_app.config["STORAGE_ROOT"])
        size = path.stat().st_size
        target.platform_metadata = {**(target.platform_metadata or {}), "file_size": size, "uploaded_bytes": (target.platform_metadata or {}).get("uploaded_bytes", 0)}
        db.session.commit()
        headers = {"Authorization": f"Bearer {token}"}
        session_url = self._session_url(target)
        offset = 0

        if session_url:
            self._validate_session_url(session_url)
            response = self.http.request(
                "PUT",
                session_url,
                headers={**headers, "Content-Range": f"bytes */{size}", "Content-Length": "0"},
                content=b"",
            )
            if response.status_code in (200, 201):
                return self._completed_result(self._check(response), target)
            if response.status_code in (404, 410):
                target.upload_session_encrypted = None
                target.remote_upload_id = None
                target.platform_metadata = {**(target.platform_metadata or {}), "uploaded_bytes": 0}
                db.session.commit()
                session_url = None
            else:
                self._check(response, allow=(308,))
                range_header = response.headers.get("Range", "")
                if range_header.startswith("bytes=0-"):
                    offset = int(range_header.split("-", 1)[1]) + 1
                target.platform_metadata = {**(target.platform_metadata or {}), "uploaded_bytes": offset}
                db.session.commit()

        if not session_url:
            response = self.http.request(
                "POST",
                "https://www.googleapis.com/upload/youtube/v3/videos",
                headers={
                    **headers,
                    "X-Upload-Content-Type": media.mime_type,
                    "X-Upload-Content-Length": str(size),
                    "Content-Type": "application/json; charset=UTF-8",
                },
                params={
                    "uploadType": "resumable",
                    "part": "snippet,status",
                    "notifySubscribers": str(bool((target.platform_metadata or {}).get("notifySubscribers", True))).lower(),
                },
                json=self._video_body(target, media),
            )
            self._check(response)
            session_url = response.headers.get("Location")
            if not session_url:
                raise ExternalAPIError("YouTube did not return a resumable upload URI.", code="INVALID_PLATFORM_RESPONSE", status_code=502)
            self._validate_session_url(session_url)
            upload_id = (parse_qs(urlparse(session_url).query).get("upload_id") or [None])[0]
            self._persist_session(target, session_url, upload_id)

        with path.open("rb") as stream:
            stream.seek(offset)
            while offset < size:
                chunk = stream.read(min(self.chunk_size, size - offset))
                end = offset + len(chunk) - 1
                response = self.http.request(
                    "PUT",
                    session_url,
                    headers={**headers, "Content-Range": f"bytes {offset}-{end}/{size}", "Content-Type": media.mime_type},
                    content=chunk,
                    timeout=max(current_app.config["HTTP_TIMEOUT_SECONDS"], 300),
                )
                if response.status_code in (200, 201):
                    target.platform_metadata = {**(target.platform_metadata or {}), "uploaded_bytes": size}
                    db.session.commit()
                    return self._completed_result(self._check(response), target)
                self._check(response, allow=(308,))
                offset = end + 1
                target.platform_metadata = {**(target.platform_metadata or {}), "uploaded_bytes": offset}
                db.session.commit()
        raise ExternalAPIError("YouTube ended the upload without a final video resource.", code="INVALID_PLATFORM_RESPONSE", status_code=502, retryable=True)

    def get_publication_status(self, account: SocialAccount, target: PublicationTarget) -> RemoteStatus:
        if not target.remote_post_id:
            raise ValidationError("No YouTube video ID is available.", code="YOUTUBE_VIDEO_ID_MISSING")
        token = self.credentials.get_valid_access_token(account)
        payload = self._check(
            self.http.request(
                "GET",
                "https://www.googleapis.com/youtube/v3/videos",
                headers={"Authorization": f"Bearer {token}"},
                params={"part": "status,processingDetails", "id": target.remote_post_id},
            )
        )
        items = payload.get("items") or []
        if not items:
            return RemoteStatus(PublicationStatus.PROCESSING, "not_yet_available", target.remote_post_id)
        video = items[0]
        status = video.get("status") or {}
        processing = video.get("processingDetails") or {}
        upload_status = status.get("uploadStatus", "uploaded")
        processing_status = processing.get("processingStatus", "processing")
        if upload_status in {"failed", "rejected", "deleted"} or processing_status in {"failed", "terminated"}:
            return RemoteStatus(
                PublicationStatus.FAILED,
                processing_status if processing_status in {"failed", "terminated"} else upload_status,
                target.remote_post_id,
                {"error_code": "YOUTUBE_PROCESSING_FAILED", "error_message": status.get("rejectionReason") or status.get("failureReason")},
            )
        if upload_status == "processed" or processing_status == "succeeded":
            return RemoteStatus(PublicationStatus.PUBLISHED, "processed", target.remote_post_id, {"privacyStatus": status.get("privacyStatus")})
        return RemoteStatus(PublicationStatus.PROCESSING, processing_status, target.remote_post_id, {"uploadStatus": upload_status})
