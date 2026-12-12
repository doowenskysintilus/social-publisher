"""LinkedIn Posts, Images and Videos APIs (learn.microsoft.com/linkedin, checked 2026-12)."""
from __future__ import annotations

import re
from urllib.parse import quote, urlencode, urlparse

from flask import current_app

from app.extensions import db
from app.models import MediaFile, MediaType, PublicationStatus, PublicationTarget, SocialAccount, User
from app.platforms.base import AccountInfo, BasePlatformConnector, ConnectedAccount, PublishResult, RemoteStatus, TokenBundle
from app.platforms.base.errors import retry_after
from app.platforms.base.utils import caption_with_hashtags, expiry_from, local_media_path
from app.services.credential_service import CredentialService
from app.utils.errors import (
    AppError,
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    ExternalAPIError,
    UnsupportedOperationError,
    ValidationError,
)

# "little" text format: every reserved character must be escaped. "#word" stays a hashtag.
_RESERVED = re.compile(r"([\\|{}@\[\]()<>*_~]|#(?!\w))")


def escape_commentary(text: str) -> str:
    return _RESERVED.sub(r"\\\1", text)


class LinkedInConnector(BasePlatformConnector):
    platform = "linkedin"
    supported_media = frozenset({MediaType.IMAGE.value, MediaType.VIDEO.value})
    api = "https://api.linkedin.com"

    def __init__(self, http=None) -> None:
        super().__init__(http)
        self.credentials = CredentialService()

    def _config(self, *names: str) -> list[str]:
        values = [current_app.config.get(name, "") for name in names]
        if not all(values):
            raise ConfigurationError(f"LinkedIn OAuth is not configured: {', '.join(names)} are required.")
        return values

    def build_authorization_url(self, user: User, redirect_uri: str, *, state: str, code_challenge: str | None = None) -> str:
        client_id, _ = self._config("LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET")
        scopes = ["openid", "profile", "w_member_social"]
        # Company Pages need a LinkedIn-approved product; asking without it fails the whole login.
        if current_app.config["LINKEDIN_ORGANIZATION_ACCESS"]:
            scopes += ["r_organization_admin", "w_organization_social"]
        query = urlencode({"response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri, "state": state, "scope": " ".join(scopes)})
        return f"https://www.linkedin.com/oauth/v2/authorization?{query}"

    def _headers(self, token: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {token}",
            "Linkedin-Version": current_app.config["LINKEDIN_API_VERSION"],
            "X-Restli-Protocol-Version": "2.0.0",
        }

    def _check(self, response, *, allowed: tuple[int, ...] = (200, 201)) -> dict:
        if response.status_code in allowed:
            return self.http.json(response) if response.content else {}
        if response.status_code == 401:
            raise AuthenticationError("The LinkedIn access token is invalid or expired.", code="REAUTHORIZATION_REQUIRED")
        if response.status_code == 403:
            raise AuthorizationError("LinkedIn refused this action: check the app products and your Page role.", code="LINKEDIN_PERMISSION_DENIED")
        if response.status_code == 429 or response.status_code >= 500:
            raise ExternalAPIError(
                "LinkedIn is temporarily unable to process the request.",
                code="LINKEDIN_RATE_LIMITED" if response.status_code == 429 else "LINKEDIN_TRANSIENT_ERROR",
                status_code=429 if response.status_code == 429 else 502,
                retryable=True,
                retry_after=retry_after(response),
            )
        raise ValidationError(f"LinkedIn rejected the request (HTTP {response.status_code}).", code="LINKEDIN_REQUEST_REJECTED")

    def connect_account(self, user: User, code: str, redirect_uri: str, *, code_verifier: str | None = None) -> list[ConnectedAccount]:
        client_id, client_secret = self._config("LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET")
        payload = self._check(
            self.http.request(
                "POST",
                "https://www.linkedin.com/oauth/v2/accessToken",
                data={"grant_type": "authorization_code", "code": code, "client_id": client_id, "client_secret": client_secret, "redirect_uri": redirect_uri},
            )
        )
        token = payload.get("access_token")
        if not token:
            raise AuthenticationError("LinkedIn did not return an access token.", code="LINKEDIN_TOKEN_MISSING")
        scopes = [item for item in re.split(r"[ ,]+", payload.get("scope") or "") if item]
        tokens = TokenBundle(access_token=token, refresh_token=payload.get("refresh_token"), expires_at=expiry_from(payload.get("expires_in")), scopes=scopes)
        profile = self._check(self.http.request("GET", f"{self.api}/v2/userinfo", headers={"Authorization": f"Bearer {token}"}))
        if not profile.get("sub"):
            raise ValidationError("LinkedIn did not return a member identifier.", code="LINKEDIN_ACCOUNT_MISSING")
        name = profile.get("name") or "Profil LinkedIn"
        accounts = [
            ConnectedAccount(
                info=AccountInfo(platform_account_id=f"urn:li:person:{profile['sub']}", display_name=name, username=name, avatar_url=profile.get("picture"), data={"kind": "PROFILE"}),
                tokens=tokens,
            )
        ]
        if "w_organization_social" in scopes:
            pages = self._check(
                self.http.request(
                    "GET",
                    f"{self.api}/rest/organizationAcls",
                    headers=self._headers(token),
                    params={"q": "roleAssignee", "role": "ADMINISTRATOR", "state": "APPROVED", "count": 100},
                )
            )
            for element in pages.get("elements", []):
                urn = element.get("organization") or element.get("organizationTarget")
                if urn:
                    label = f"Page LinkedIn {urn.rsplit(':', 1)[-1]}"
                    accounts.append(ConnectedAccount(info=AccountInfo(platform_account_id=urn, display_name=label, data={"kind": "PAGE"}), tokens=tokens))
        return accounts

    def refresh_token(self, account: SocialAccount) -> None:
        raise UnsupportedOperationError("LinkedIn tokens last 60 days; reconnect the account.", code="REAUTHORIZATION_REQUIRED")

    def get_account_info(self, account: SocialAccount) -> dict:
        token = self.credentials.get_valid_access_token(account)
        profile = self._check(self.http.request("GET", f"{self.api}/v2/userinfo", headers={"Authorization": f"Bearer {token}"}))
        return {"member": profile}

    def validate_media(self, media: MediaFile, target: PublicationTarget | None = None) -> None:
        if media.media_type == MediaType.IMAGE.value:
            if media.mime_type not in {"image/jpeg", "image/png"}:
                raise ValidationError("LinkedIn accepts JPEG and PNG images in this application.")
            if media.width and media.height and media.width * media.height >= 36_152_320:
                raise ValidationError("LinkedIn images must stay under 36,152,320 pixels.")
        elif media.media_type == MediaType.VIDEO.value:
            if media.mime_type != "video/mp4":
                raise ValidationError("LinkedIn videos must be MP4.")
            if media.duration_ms and not 3_000 <= media.duration_ms <= 1_800_000:
                raise ValidationError("LinkedIn videos must last between 3 seconds and 30 minutes.")
            if media.byte_size > 500 * 1024 * 1024:
                raise ValidationError("LinkedIn videos cannot exceed 500 MB.")
        else:
            raise ValidationError("Unsupported media type for LinkedIn.")

    def validate_publication(self, target: PublicationTarget, media: MediaFile | None) -> None:
        text = caption_with_hashtags(target.caption, target.hashtags or [])
        if media is None and not text:
            raise ValidationError("A LinkedIn text post requires a caption.")
        if len(text) > 3000:
            raise ValidationError("LinkedIn posts cannot exceed 3000 characters.")
        if (target.platform_metadata or {}).get("visibility", "PUBLIC") not in {"PUBLIC", "CONNECTIONS"}:
            raise ValidationError("LinkedIn visibility must be PUBLIC or CONNECTIONS.")
        if media is not None:
            self.validate_media(media, target)

    def _set_flag(self, target: PublicationTarget, value: bool) -> None:
        target.platform_metadata = {**(target.platform_metadata or {}), "post_requested": value}
        db.session.commit()

    def _create_post(self, account: SocialAccount, target: PublicationTarget, content: dict | None) -> PublishResult:
        unknown = AppError(
            "LinkedIn did not confirm the publication. Check the page before retrying, to avoid a duplicate post.",
            code="PUBLICATION_OUTCOME_UNKNOWN",
            status_code=409,
        )
        # Set while a request is unanswered, so an interrupted worker never posts twice.
        if (target.platform_metadata or {}).get("post_requested"):
            raise unknown
        token = self.credentials.get_valid_access_token(account)
        body = {
            "author": account.platform_account_id,
            "commentary": escape_commentary(caption_with_hashtags(target.caption, target.hashtags or [])),
            "visibility": (target.platform_metadata or {}).get("visibility", "PUBLIC"),
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [], "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED",
            "isReshareDisabledByAuthor": False,
            **({"content": {"media": content}} if content else {}),
        }
        self._set_flag(target, True)
        try:
            response = self.http.request("POST", f"{self.api}/rest/posts", headers=self._headers(token), json=body)
        except ExternalAPIError as exc:
            if exc.code == "PLATFORM_TIMEOUT":
                raise unknown from exc
            self._set_flag(target, False)
            raise
        if response.status_code >= 500:
            raise unknown
        if response.status_code != 201:
            self._set_flag(target, False)
            self._check(response, allowed=(201,))
        post_id = response.headers.get("x-restli-id")
        if not post_id:
            raise unknown
        target.remote_post_id = post_id
        db.session.commit()
        return PublishResult(PublicationStatus.PUBLISHED, remote_post_id=post_id, remote_status="PUBLISHED")

    @staticmethod
    def _upload_url(url: str) -> str:
        parsed = urlparse(url or "")
        host = parsed.hostname or ""
        if parsed.scheme != "https" or not (host == "linkedin.com" or host.endswith(".linkedin.com")):
            raise ExternalAPIError("LinkedIn returned an unsafe upload URL.", code="UNSAFE_UPLOAD_URI", status_code=502)
        return url

    def _initialize(self, token: str, kind: str, request: dict) -> dict:
        response = self.http.request(
            "POST",
            f"{self.api}/rest/{kind}?action=initializeUpload",
            headers=self._headers(token),
            json={"initializeUploadRequest": request},
        )
        return self._check(response).get("value") or {}

    def publish_text(self, account: SocialAccount, target: PublicationTarget) -> PublishResult:
        self.validate_publication(target, None)
        return self._create_post(account, target, None)

    def publish_image(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> PublishResult:
        self.validate_publication(target, media)
        token = self.credentials.get_valid_access_token(account)
        value = self._initialize(token, "images", {"owner": account.platform_account_id})
        if not value.get("image"):
            raise ExternalAPIError("LinkedIn returned no image identifier.", code="INVALID_PLATFORM_RESPONSE", status_code=502)
        path = local_media_path(media, current_app.config["STORAGE_ROOT"])
        response = self.http.request(
            "PUT",
            self._upload_url(value.get("uploadUrl")),
            headers={"Authorization": f"Bearer {token}"},
            content=path.read_bytes(),
            timeout=max(current_app.config["HTTP_TIMEOUT_SECONDS"], 300),
        )
        self._check(response)
        return self._create_post(account, target, {"id": value["image"]})

    def publish_video(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> PublishResult:
        self.validate_publication(target, media)
        if (target.platform_metadata or {}).get("upload_complete") and target.remote_upload_id:
            return self.finalize_publication(account, target, media)
        token = self.credentials.get_valid_access_token(account)
        path = local_media_path(media, current_app.config["STORAGE_ROOT"])
        value = self._initialize(
            token,
            "videos",
            {"owner": account.platform_account_id, "fileSizeBytes": path.stat().st_size, "uploadCaptions": False, "uploadThumbnail": False},
        )
        video, parts = value.get("video"), value.get("uploadInstructions") or []
        if not video or not parts:
            raise ExternalAPIError("LinkedIn returned no video upload instructions.", code="INVALID_PLATFORM_RESPONSE", status_code=502)
        target.remote_upload_id = video
        db.session.commit()
        etags = []
        with path.open("rb") as stream:
            for part in parts:
                stream.seek(part["firstByte"])
                response = self.http.request(
                    "PUT",
                    self._upload_url(part.get("uploadUrl")),
                    headers={"Content-Type": "application/octet-stream"},
                    content=stream.read(part["lastByte"] - part["firstByte"] + 1),
                    timeout=max(current_app.config["HTTP_TIMEOUT_SECONDS"], 300),
                )
                self._check(response)
                etags.append((response.headers.get("ETag") or "").strip('"'))
        finished = self.http.request(
            "POST",
            f"{self.api}/rest/videos?action=finalizeUpload",
            headers=self._headers(token),
            json={"finalizeUploadRequest": {"video": video, "uploadToken": value.get("uploadToken", ""), "uploadedPartIds": etags}},
        )
        self._check(finished)
        target.platform_metadata = {**(target.platform_metadata or {}), "upload_complete": True}
        db.session.commit()
        return PublishResult(PublicationStatus.PROCESSING, remote_upload_id=video, remote_status="PROCESSING")

    def finalize_publication(self, account: SocialAccount, target: PublicationTarget, media: MediaFile | None) -> PublishResult:
        if target.remote_post_id:
            return PublishResult(PublicationStatus.PUBLISHED, remote_post_id=target.remote_post_id, remote_status="PUBLISHED")
        if not target.remote_upload_id:
            raise ValidationError("No LinkedIn video exists.", code="LINKEDIN_VIDEO_MISSING")
        token = self.credentials.get_valid_access_token(account)
        video = self._check(
            self.http.request("GET", f"{self.api}/rest/videos/{quote(target.remote_upload_id, safe='')}", headers=self._headers(token))
        )
        status = video.get("status") or "PROCESSING"
        if status == "PROCESSING_FAILED":
            return PublishResult(
                PublicationStatus.FAILED,
                remote_status=status,
                metadata={"error_code": "LINKEDIN_VIDEO_PROCESSING_FAILED", "error_message": video.get("processingFailureReason"), "retryable": False},
            )
        if status != "AVAILABLE":
            return PublishResult(PublicationStatus.PROCESSING, remote_upload_id=target.remote_upload_id, remote_status=status)
        title = target.title or (media.original_filename if media else "Video")
        return self._create_post(account, target, {"title": title, "id": target.remote_upload_id})

    def get_publication_status(self, account: SocialAccount, target: PublicationTarget) -> RemoteStatus:
        if target.remote_post_id:
            return RemoteStatus(PublicationStatus.PUBLISHED, "PUBLISHED", target.remote_post_id)
        result = self.finalize_publication(account, target, target.media_file)
        return RemoteStatus(result.status, result.remote_status or "", result.remote_post_id, result.metadata)
