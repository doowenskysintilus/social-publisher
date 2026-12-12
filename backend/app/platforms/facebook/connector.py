from __future__ import annotations

from urllib.parse import urlencode

from flask import current_app

from app.models import MediaFile, MediaType, PublicationStatus, PublicationTarget, SocialAccount, User
from app.platforms.base import AccountInfo, BasePlatformConnector, ConnectedAccount, PublishResult, RemoteStatus, TokenBundle
from app.platforms.base.utils import caption_with_hashtags, expiry_from, local_media_path
from app.platforms.meta.client import MetaGraphClient
from app.services.credential_service import CredentialService
from app.utils.errors import AuthorizationError, ConfigurationError, UnsupportedOperationError, ValidationError


class FacebookConnector(BasePlatformConnector):
    platform = "facebook"
    supported_media = frozenset({MediaType.IMAGE.value, MediaType.VIDEO.value})
    required_scopes = {
        "pages_show_list",
        "pages_read_engagement",
        "pages_manage_posts",
        "pages_manage_engagement",
        "pages_read_user_engagement",
        "publish_video",
    }

    def __init__(self, http=None) -> None:
        super().__init__(http)
        self.graph = MetaGraphClient(self.http)
        self.credentials = CredentialService()

    def _config(self, *names: str) -> list[str]:
        values = [current_app.config.get(name, "") for name in names]
        if not all(values):
            raise ConfigurationError(f"Facebook OAuth is not configured: {', '.join(names)} are required.")
        return values

    def build_authorization_url(self, user: User, redirect_uri: str, *, state: str, code_challenge: str | None = None) -> str:
        app_id, _ = self._config("META_APP_ID", "META_APP_SECRET")
        query = urlencode(
            {
                "client_id": app_id,
                "redirect_uri": redirect_uri,
                "state": state,
                "response_type": "code",
                "scope": ",".join(sorted(self.required_scopes)),
            }
        )
        return f"https://www.facebook.com/{self.graph.version}/dialog/oauth?{query}"

    def connect_account(self, user: User, code: str, redirect_uri: str, *, code_verifier: str | None = None) -> list[ConnectedAccount]:
        app_id, app_secret = self._config("META_APP_ID", "META_APP_SECRET")
        short_lived = self.graph.request(
            "GET",
            "/oauth/access_token",
            params={"client_id": app_id, "client_secret": app_secret, "redirect_uri": redirect_uri, "code": code},
        )
        long_lived = self.graph.request(
            "GET",
            "/oauth/access_token",
            params={
                "client_id": app_id,
                "client_secret": app_secret,
                "grant_type": "fb_exchange_token",
                "fb_exchange_token": short_lived.get("access_token", ""),
            },
        )
        user_token = long_lived.get("access_token") or short_lived.get("access_token")
        if not user_token:
            raise AuthorizationError("Facebook did not return a user access token.", code="FACEBOOK_TOKEN_MISSING")

        permissions = self.graph.request("GET", "/me/permissions", token=user_token)
        granted = {
            item.get("permission")
            for item in permissions.get("data", [])
            if isinstance(item, dict) and item.get("status") == "granted"
        }
        missing = sorted(self.required_scopes - granted)
        if missing:
            raise AuthorizationError(
                "Facebook authorization is missing permissions required for Page publishing.",
                code="FACEBOOK_SCOPES_MISSING",
                details={"missing_scopes": missing},
            )

        accounts: list[ConnectedAccount] = []
        after = None
        for _ in range(50):
            params = {"fields": "id,name,access_token,tasks", "limit": 100}
            if after:
                params["after"] = after
            pages = self.graph.request("GET", "/me/accounts", token=user_token, params=params)
            for page in pages.get("data", []):
                page_token = page.get("access_token")
                if not page.get("id") or not page_token:
                    continue
                tasks = set(page.get("tasks") or [])
                if tasks and not tasks.intersection({"CREATE_CONTENT", "MANAGE", "MODERATE"}):
                    continue
                accounts.append(
                    ConnectedAccount(
                        info=AccountInfo(
                            platform_account_id=str(page["id"]),
                            display_name=page.get("name") or f"Facebook Page {page['id']}",
                            username=page.get("name"),
                            data={"tasks": sorted(tasks), "token_type": "PAGE"},
                        ),
                        tokens=TokenBundle(
                            access_token=page_token,
                            expires_at=expiry_from(long_lived.get("expires_in")),
                            scopes=sorted(granted),
                        ),
                    )
                )
            after = (pages.get("paging") or {}).get("cursors", {}).get("after")
            if not after or not pages.get("data"):
                break
        if not accounts:
            raise AuthorizationError(
                "No Facebook Page with content-publishing access was returned for this user.",
                code="FACEBOOK_NO_PUBLISHABLE_PAGE",
            )
        return accounts

    def refresh_token(self, account: SocialAccount) -> None:
        raise UnsupportedOperationError(
            "Facebook Page access tokens cannot be refreshed by this connector. Reauthorize the Page connection.",
            code="FACEBOOK_REAUTHORIZATION_REQUIRED",
        )

    def get_account_info(self, account: SocialAccount) -> dict:
        token = self.credentials.get_valid_access_token(account)
        return self.graph.request(
            "GET",
            f"/{account.platform_account_id}",
            token=token,
            params={"fields": "id,name,link,fan_count,picture{url}"},
        )

    def validate_media(self, media: MediaFile, target: PublicationTarget | None = None) -> None:
        if media.media_type == MediaType.IMAGE.value:
            if media.mime_type not in {"image/jpeg", "image/png"}:
                raise ValidationError("Facebook Page photo publishing accepts JPEG and PNG files in this application.")
            if media.byte_size > 10 * 1024 * 1024:
                raise ValidationError("Facebook Page photos cannot exceed 10 MB.")
        elif media.media_type == MediaType.VIDEO.value:
            if media.mime_type != "video/mp4":
                raise ValidationError("Facebook Page video uploads must use MP4 in this application.")
        else:
            raise ValidationError("Unsupported media type for Facebook Pages.")

    def validate_publication(self, target: PublicationTarget, media: MediaFile | None) -> None:
        text = caption_with_hashtags(target.caption, target.hashtags or [])
        if media is None and not text:
            raise ValidationError("A Facebook text-only post requires a caption.")
        if media:
            self.validate_media(media, target)
        scopes = set(target.social_account.scopes or [])
        required = {"pages_show_list", "pages_read_engagement", "pages_manage_posts"}
        if not required.issubset(scopes):
            raise AuthorizationError(
                "The Facebook Page token lacks required publishing permissions.",
                code="FACEBOOK_SCOPES_MISSING",
                details={"missing_scopes": sorted(required - scopes)},
            )

    def publish_text(self, account: SocialAccount, target: PublicationTarget) -> PublishResult:
        token = self.credentials.get_valid_access_token(account)
        payload = self.graph.request(
            "POST",
            f"/{account.platform_account_id}/feed",
            token=token,
            data={"message": caption_with_hashtags(target.caption, target.hashtags or []), "published": "true"},
        )
        return PublishResult(PublicationStatus.PUBLISHED, remote_post_id=payload.get("id"), remote_status="PUBLISHED")

    def publish_image(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> PublishResult:
        token = self.credentials.get_valid_access_token(account)
        path = local_media_path(media, current_app.config["STORAGE_ROOT"])
        with path.open("rb") as stream:
            payload = self.graph.request(
                "POST",
                f"/{account.platform_account_id}/photos",
                token=token,
                data={"caption": caption_with_hashtags(target.caption, target.hashtags or []), "published": "true"},
                files={"source": (media.original_filename, stream, media.mime_type)},
                timeout=max(current_app.config["HTTP_TIMEOUT_SECONDS"], 120),
            )
        return PublishResult(
            PublicationStatus.PUBLISHED,
            remote_post_id=payload.get("post_id") or payload.get("id"),
            remote_status="PUBLISHED",
            metadata={"photo_id": payload.get("id")},
        )

    def publish_video(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> PublishResult:
        token = self.credentials.get_valid_access_token(account)
        path = local_media_path(media, current_app.config["STORAGE_ROOT"])
        with path.open("rb") as stream:
            payload = self.graph.request(
                "POST",
                f"/{account.platform_account_id}/videos",
                token=token,
                host="graph-video.facebook.com",
                data={
                    "title": target.title or media.original_filename,
                    "description": caption_with_hashtags(target.description or target.caption, target.hashtags or []),
                },
                files={"source": (media.original_filename, stream, media.mime_type)},
                timeout=max(current_app.config["HTTP_TIMEOUT_SECONDS"], 600),
            )
        return PublishResult(PublicationStatus.PROCESSING, remote_post_id=payload.get("id"), remote_status="PROCESSING")

    def get_publication_status(self, account: SocialAccount, target: PublicationTarget) -> RemoteStatus:
        if not target.remote_post_id:
            raise ValidationError("No Facebook publication identifier is available.", code="FACEBOOK_POST_ID_MISSING")
        if target.media_file and target.media_file.media_type != MediaType.VIDEO.value:
            return RemoteStatus(PublicationStatus.PUBLISHED, "PUBLISHED", target.remote_post_id)
        token = self.credentials.get_valid_access_token(account)
        payload = self.graph.request(
            "GET",
            f"/{target.remote_post_id}",
            token=token,
            params={"fields": "id,permalink_url,status{processing_phase{status},video_status}"},
        )
        status = payload.get("status") or {}
        phase = (status.get("processing_phase") or {}).get("status", "")
        if phase.lower() in {"error", "failed"}:
            return RemoteStatus(PublicationStatus.FAILED, phase or "FAILED", target.remote_post_id, {"error_code": "FACEBOOK_VIDEO_PROCESSING_FAILED"})
        if phase.lower() in {"complete", "ready", "finished"} or status.get("video_status") == "ready":
            return RemoteStatus(PublicationStatus.PUBLISHED, phase or "READY", target.remote_post_id, {"permalink_url": payload.get("permalink_url")})
        return RemoteStatus(PublicationStatus.PROCESSING, phase or "PROCESSING", target.remote_post_id)
