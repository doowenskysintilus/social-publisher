from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from app.models import MediaFile, PublicationTarget, SocialAccount, User
from app.platforms.base.http_client import OfficialHTTPClient
from app.platforms.base.models import ConnectedAccount, RemoteStatus


class BasePlatformConnector(ABC):
    """Shared OAuth/validation contract; publishing uses segregated capabilities."""

    platform: ClassVar[str]
    supported_media: ClassVar[frozenset[str]] = frozenset()

    def __init__(self, http: OfficialHTTPClient | None = None) -> None:
        self.http = http or OfficialHTTPClient()

    @abstractmethod
    def build_authorization_url(
        self,
        user: User,
        redirect_uri: str,
        *,
        state: str,
        code_challenge: str | None = None,
    ) -> str:
        """Build an official OAuth URL from an externally managed state."""

    @abstractmethod
    def connect_account(
        self,
        user: User,
        code: str,
        redirect_uri: str,
        *,
        code_verifier: str | None = None,
    ) -> list[ConnectedAccount]:
        """Exchange an authorization code and discover connectable accounts."""

    @abstractmethod
    def refresh_token(self, account: SocialAccount) -> None:
        """Refresh and securely persist credentials when the platform supports it."""

    @abstractmethod
    def get_account_info(self, account: SocialAccount) -> dict:
        """Read current public account metadata using the official API."""

    @abstractmethod
    def validate_media(self, media: MediaFile, target: PublicationTarget | None = None) -> None:
        """Raise ValidationError if the media cannot be published by this connector."""

    @abstractmethod
    def validate_publication(self, target: PublicationTarget, media: MediaFile | None) -> None:
        """Validate the complete target without causing a remote publication."""

    @abstractmethod
    def get_publication_status(self, account: SocialAccount, target: PublicationTarget) -> RemoteStatus:
        """Return a normalized remote status without changing local state."""
