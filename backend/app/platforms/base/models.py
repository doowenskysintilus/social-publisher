from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app.models import PublicationStatus


@dataclass(slots=True)
class TokenBundle:
    access_token: str
    refresh_token: str | None = None
    token_type: str = "Bearer"
    expires_at: datetime | None = None
    refresh_expires_at: datetime | None = None
    scopes: list[str] = field(default_factory=list)


@dataclass(slots=True)
class AccountInfo:
    platform_account_id: str
    display_name: str
    username: str | None = None
    avatar_url: str | None = None
    data: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ConnectedAccount:
    info: AccountInfo
    tokens: TokenBundle


@dataclass(slots=True)
class PublishResult:
    status: PublicationStatus
    remote_post_id: str | None = None
    remote_upload_id: str | None = None
    remote_status: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class RemoteStatus:
    status: PublicationStatus
    remote_status: str
    remote_post_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
