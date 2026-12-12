from __future__ import annotations

import hashlib
import hmac
from urllib.parse import urlencode

from flask import current_app
from sqlalchemy import select

from app.extensions import db
from app.models import AccountStatus, MediaFile, MediaStatus, MediaType, PublicationStatus, PublicationTarget, SocialAccount, User
from app.models.mixins import utc_now
from app.platforms.base import AccountInfo, BasePlatformConnector, ConnectedAccount, PublishResult, RemoteStatus, TokenBundle
from app.platforms.base.utils import caption_with_hashtags, expiry_from, local_media_path
from app.platforms.meta.client import MetaGraphClient
from app.services.credential_service import CredentialService
from app.services.media_delivery_service import MediaDeliveryService
from app.utils.errors import AuthenticationError, ConfigurationError, ExternalAPIError, ValidationError


class InstagramConnector(BasePlatformConnector):
    platform = "instagram"
    supported_media = frozenset({MediaType.IMAGE.value, MediaType.VIDEO.value})
    required_scopes = ["instagram_basic", "instagram_content_publish"]

    def __init__(self, http=None) -> None:
        super().__init__(http)
        self.graph = MetaGraphClient(self.http)
        self.credentials = CredentialService()
        self.delivery = MediaDeliveryService()

    def _config(self, *names: str) -> list[str]:
        values = [current_app.config.get(name, "") for name in names]
        if not all(values):
            raise ConfigurationError(f"Instagram Unified Login is not configured: {', '.join(names)} are required.")
        return values

    def build_authorization_url(self, user: User, redirect_uri: str, *, state: str, code_challenge: str | None = None) -> str:
        app_id, _, config_id = self._config("META_APP_ID", "META_APP_SECRET", "META_INSTAGRAM_CONFIG_ID")
        query = urlencode(
            {
                "client_id": app_id,
                "config_id": config_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "display": "popup",
                "prompt": "login",
                "state": state,
            }
        )
        return f"https://www.facebook.com/dialog/oauth?{query}"

    def connect_account(self, user: User, code: str, redirect_uri: str, *, code_verifier: str | None = None) -> list[ConnectedAccount]:
        app_id, app_secret, config_id = self._config("META_APP_ID", "META_APP_SECRET", "META_INSTAGRAM_CONFIG_ID")
        token_payload = self.graph.request(
            "GET",
            "/oauth/access_token",
            params={"client_id": app_id, "client_secret": app_secret, "code": code},
        )
        token = token_payload.get("access_token")
        if not token:
            raise AuthenticationError("Meta did not return an Instagram access token.", code="INSTAGRAM_TOKEN_MISSING")
        identity = self.graph.request("GET", "/me", token=token, params={"fields": "client_business_id"})
        client_business_id = identity.get("client_business_id")
        if not client_business_id:
            raise ValidationError("The Unified Login token has no client_business_id.", code="INSTAGRAM_BUSINESS_MISSING")

        accounts = []
        after = None
        for _ in range(50):
            params = {"fields": "id,username", "limit": 100}
            if after:
                params["after"] = after
            assigned = self.graph.request("GET", "/me/assigned_instagram_accounts", token=token, params=params)
            for item in assigned.get("data", []):
                if not item.get("id"):
                    continue
                accounts.append(
                    ConnectedAccount(
                        info=AccountInfo(
                            platform_account_id=str(item["id"]),
                            display_name=item.get("username") or f"Instagram {item['id']}",
                            username=item.get("username"),
                            data={
                                "client_business_id": client_business_id,
                                "system_user_id": identity.get("id"),
                                "config_id": config_id,
                                "login_type": "UNIFIED",
                            },
                        ),
                        tokens=TokenBundle(
                            access_token=token,
                            expires_at=expiry_from(token_payload.get("expires_in")),
                            scopes=self.required_scopes.copy(),
                        ),
                    )
                )
            after = (assigned.get("paging") or {}).get("cursors", {}).get("after")
            if not after or not assigned.get("data"):
                break
        if not accounts:
            raise ValidationError(
                "No professional Instagram account was shared through Unified Login.",
                code="INSTAGRAM_ACCOUNT_MISSING",
            )
        return accounts

    def refresh_token(self, account: SocialAccount) -> None:
        credential = account.credential
        if not credential:
            raise AuthenticationError("Instagram reauthorization is required.", code="REAUTHORIZATION_REQUIRED")
        if credential.expires_at is None:
            account.last_refreshed_at = utc_now()
            account.status = AccountStatus.CONNECTED.value
            db.session.commit()
            return
        app_secret = self._config("META_APP_SECRET")[0]
        client_business_id = (account.account_data or {}).get("client_business_id")
        if not client_business_id:
            raise AuthenticationError("Instagram client business information is missing; reauthorize the account.", code="REAUTHORIZATION_REQUIRED")
        token = self.credentials.get_access_token(account)
        proof = hmac.new(app_secret.encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()
        payload = self.graph.request(
            "POST",
            f"/{client_business_id}/system_user_access_tokens",
            data={"access_token": token, "appsecret_proof": proof, "fetch_only": "true"},
        )
        new_token = payload.get("access_token")
        if not new_token:
            raise AuthenticationError("Meta did not return a refreshed system-user token.", code="INSTAGRAM_REFRESH_FAILED")
        self.credentials.save_tokens(
            account,
            TokenBundle(
                access_token=new_token,
                expires_at=expiry_from(payload.get("expires_in")),
                scopes=account.scopes or self.required_scopes,
            ),
        )

    def get_account_info(self, account: SocialAccount) -> dict:
        token = self.credentials.get_valid_access_token(account)
        return self.graph.request(
            "GET",
            f"/{account.platform_account_id}",
            token=token,
            params={"fields": "id,username"},
        )

    def _carousel_ids(self, target: PublicationTarget) -> list[str]:
        value = (target.platform_metadata or {}).get("carousel_media_ids") or []
        return [str(item) for item in value]

    def _carousel_media(self, account: SocialAccount, target: PublicationTarget) -> list[MediaFile]:
        ids = self._carousel_ids(target)
        if not 2 <= len(ids) <= 20 or len(set(ids)) != len(ids):
            raise ValidationError("An Instagram carousel must contain between 2 and 20 distinct media items.")
        items = list(db.session.scalars(select(MediaFile).where(MediaFile.id.in_(ids), MediaFile.user_id == account.user_id)).all())
        by_id = {item.id: item for item in items}
        ordered = [by_id.get(item_id) for item_id in ids]
        if any(item is None or item.deleted_at is not None or item.status != MediaStatus.READY.value for item in ordered):
            raise ValidationError("Every Instagram carousel item must be an owned, ready media file.")
        return ordered  # type: ignore[return-value]

    def validate_media(self, media: MediaFile, target: PublicationTarget | None = None) -> None:
        if media.media_type == MediaType.IMAGE.value:
            if media.mime_type != "image/jpeg":
                raise ValidationError("Instagram publishing supports JPEG images only; convert PNG or WebP first.")
        elif media.media_type == MediaType.VIDEO.value:
            if media.mime_type not in {"video/mp4", "video/quicktime"}:
                raise ValidationError("Instagram Reels require an MP4 or MOV video.")
        else:
            raise ValidationError("Unsupported media type for Instagram.")

    def validate_publication(self, target: PublicationTarget, media: MediaFile | None) -> None:
        if media is None:
            raise ValidationError("Instagram publishing requires media; text-only posts are not supported.")
        carousel = self._carousel_media(target.social_account, target) if self._carousel_ids(target) else []
        items = carousel or [media]
        for item in items:
            self.validate_media(item, target)
        if len(caption_with_hashtags(target.caption, target.hashtags or [])) > 2200:
            raise ValidationError("Instagram captions cannot exceed 2200 characters.")
        if len(target.hashtags or []) > 30:
            raise ValidationError("Instagram allows at most 30 hashtags per post.")
        media_type = (target.platform_metadata or {}).get("media_type", "REELS")
        if any(item.media_type == MediaType.VIDEO.value for item in items) and not carousel and media_type not in {"REELS", "VIDEO"}:
            raise ValidationError("Instagram video media_type must be REELS or VIDEO.")

    def _caption(self, target: PublicationTarget) -> str:
        return caption_with_hashtags(target.caption, target.hashtags or [])

    def _create_child(self, token: str, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> str:
        data = {"is_carousel_item": "true"}
        if media.media_type == MediaType.IMAGE.value:
            data["image_url"] = self.delivery.public_url(media)
        else:
            data.update({"media_type": "VIDEO", "video_url": self.delivery.public_url(media)})
        payload = self.graph.request("POST", f"/{account.platform_account_id}/media", token=token, data=data)
        container_id = payload.get("id")
        if not container_id:
            raise ExternalAPIError("Instagram returned no carousel child container ID.", code="INVALID_PLATFORM_RESPONSE", status_code=502)
        return container_id

    def _create_container(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> str:
        token = self.credentials.get_valid_access_token(account)
        carousel_ids = self._carousel_ids(target)
        if carousel_ids:
            metadata = target.platform_metadata or {}
            child_ids = list(metadata.get("child_container_ids") or [])
            carousel = self._carousel_media(account, target)
            for index, item in enumerate(carousel):
                if index < len(child_ids):
                    continue
                child_ids.append(self._create_child(token, account, item, target))
                target.platform_metadata = {**(target.platform_metadata or {}), "child_container_ids": child_ids}
                db.session.commit()
            data = {"media_type": "CAROUSEL", "children": ",".join(child_ids), "caption": self._caption(target)}
        else:
            data = {"caption": self._caption(target)}
            if media.media_type == MediaType.IMAGE.value:
                data["image_url"] = self.delivery.public_url(media)
            else:
                data.update({"media_type": (target.platform_metadata or {}).get("media_type", "REELS"), "upload_type": "resumable"})
        metadata = target.platform_metadata or {}
        if "alt_text" in metadata and media.media_type == MediaType.IMAGE.value and not carousel_ids:
            data["alt_text"] = str(metadata["alt_text"])
        if "is_ai_generated" in metadata:
            data["is_ai_generated"] = str(bool(metadata["is_ai_generated"])).lower()
        payload = self.graph.request("POST", f"/{account.platform_account_id}/media", token=token, data=data)
        container_id = payload.get("id")
        if not container_id:
            raise ExternalAPIError("Instagram returned no media container ID.", code="INVALID_PLATFORM_RESPONSE", status_code=502)
        target.remote_upload_id = container_id
        target.platform_metadata = {**(target.platform_metadata or {}), "container_status": "IN_PROGRESS", "upload_complete": media.media_type == MediaType.IMAGE.value or bool(carousel_ids)}
        db.session.commit()
        return container_id

    def _upload_video(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> None:
        if (target.platform_metadata or {}).get("upload_complete"):
            return
        token = self.credentials.get_valid_access_token(account)
        path = local_media_path(media, current_app.config["STORAGE_ROOT"])
        size = path.stat().st_size
        with path.open("rb") as stream:
            payload = self.graph.request(
                "POST",
                f"/ig-api-upload/{self.graph.version}/{target.remote_upload_id}",
                host="rupload.facebook.com",
                versioned=False,
                headers={
                    "Authorization": f"OAuth {token}",
                    "offset": "0",
                    "file_size": str(size),
                    "Content-Length": str(size),
                    "Content-Type": "application/octet-stream",
                },
                content=stream,
                timeout=max(current_app.config["HTTP_TIMEOUT_SECONDS"], 600),
            )
        if not payload.get("success"):
            debug = payload.get("debug_info") or {}
            raise ExternalAPIError(
                "Instagram rejected the resumable video upload.",
                code="INSTAGRAM_VIDEO_UPLOAD_FAILED",
                status_code=502,
                retryable=bool(debug.get("retriable")),
            )
        target.platform_metadata = {**(target.platform_metadata or {}), "upload_complete": True}
        db.session.commit()

    def _container_status(self, account: SocialAccount, container_id: str) -> str:
        token = self.credentials.get_valid_access_token(account)
        payload = self.graph.request("GET", f"/{container_id}", token=token, params={"fields": "status_code"})
        return payload.get("status_code") or "IN_PROGRESS"

    def finalize_publication(self, account: SocialAccount, target: PublicationTarget, media: MediaFile | None) -> PublishResult:
        if target.remote_post_id:
            return PublishResult(PublicationStatus.PUBLISHED, remote_post_id=target.remote_post_id, remote_status="PUBLISHED")
        if not target.remote_upload_id:
            raise ValidationError("No Instagram media container exists.", code="INSTAGRAM_CONTAINER_MISSING")
        status = self._container_status(account, target.remote_upload_id)
        target.remote_status = status
        target.platform_metadata = {**(target.platform_metadata or {}), "container_status": status}
        db.session.commit()
        if status == "IN_PROGRESS":
            return PublishResult(PublicationStatus.PROCESSING, remote_upload_id=target.remote_upload_id, remote_status=status)
        if status in {"ERROR", "EXPIRED"}:
            return PublishResult(
                PublicationStatus.FAILED,
                remote_upload_id=target.remote_upload_id,
                remote_status=status,
                metadata={"error_code": f"INSTAGRAM_CONTAINER_{status}", "retryable": False},
            )
        if status == "PUBLISHED":
            return PublishResult(PublicationStatus.PUBLISHED, remote_post_id=target.remote_post_id, remote_upload_id=target.remote_upload_id, remote_status=status)
        if status != "FINISHED":
            raise ExternalAPIError("Instagram returned an unknown container status.", code="INVALID_PLATFORM_RESPONSE", status_code=502, retryable=True)
        token = self.credentials.get_valid_access_token(account)
        payload = self.graph.request(
            "POST",
            f"/{account.platform_account_id}/media_publish",
            token=token,
            data={"creation_id": target.remote_upload_id},
        )
        media_id = payload.get("id")
        if not media_id:
            raise ExternalAPIError("Instagram returned no published media ID.", code="INVALID_PLATFORM_RESPONSE", status_code=502)
        target.remote_post_id = media_id
        target.platform_metadata = {**(target.platform_metadata or {}), "container_status": "PUBLISHED"}
        db.session.commit()
        return PublishResult(PublicationStatus.PUBLISHED, remote_post_id=media_id, remote_upload_id=target.remote_upload_id, remote_status="PUBLISHED")

    def _publish(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> PublishResult:
        self.validate_publication(target, media)
        if target.remote_post_id:
            return PublishResult(PublicationStatus.PUBLISHED, remote_post_id=target.remote_post_id, remote_status="PUBLISHED")
        if not target.remote_upload_id:
            self._create_container(account, media, target)
        is_carousel = bool(self._carousel_ids(target))
        if media.media_type == MediaType.VIDEO.value and not is_carousel:
            self._upload_video(account, media, target)
        return self.finalize_publication(account, target, media)

    def publish_image(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> PublishResult:
        return self._publish(account, media, target)

    def publish_video(self, account: SocialAccount, media: MediaFile, target: PublicationTarget) -> PublishResult:
        return self._publish(account, media, target)

    def get_publication_status(self, account: SocialAccount, target: PublicationTarget) -> RemoteStatus:
        if target.remote_post_id:
            token = self.credentials.get_valid_access_token(account)
            payload = self.graph.request(
                "GET",
                f"/{target.remote_post_id}",
                token=token,
                params={"fields": "id,permalink_url,media_type,media_product_type"},
            )
            return RemoteStatus(PublicationStatus.PUBLISHED, "PUBLISHED", target.remote_post_id, payload)
        if not target.remote_upload_id:
            raise ValidationError("No Instagram container or media ID is available.", code="INSTAGRAM_CONTAINER_MISSING")
        status = self._container_status(account, target.remote_upload_id)
        if status == "FINISHED":
            return RemoteStatus(PublicationStatus.PROCESSING, status, metadata={"ready_to_publish": True})
        if status in {"ERROR", "EXPIRED"}:
            return RemoteStatus(PublicationStatus.FAILED, status, metadata={"error_code": f"INSTAGRAM_CONTAINER_{status}"})
        if status == "PUBLISHED":
            return RemoteStatus(PublicationStatus.PUBLISHED, status)
        return RemoteStatus(PublicationStatus.PROCESSING, status)
