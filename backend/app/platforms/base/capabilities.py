from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.models import MediaFile, PublicationTarget, SocialAccount
from app.platforms.base.models import PublishResult


@runtime_checkable
class ImagePublisher(Protocol):
    def publish_image(
        self,
        account: SocialAccount,
        media: MediaFile,
        target: PublicationTarget,
    ) -> PublishResult: ...


@runtime_checkable
class VideoPublisher(Protocol):
    def publish_video(
        self,
        account: SocialAccount,
        media: MediaFile,
        target: PublicationTarget,
    ) -> PublishResult: ...


@runtime_checkable
class TextPublisher(Protocol):
    def publish_text(self, account: SocialAccount, target: PublicationTarget) -> PublishResult: ...


@runtime_checkable
class PublicationFinalizer(Protocol):
    def finalize_publication(
        self,
        account: SocialAccount,
        target: PublicationTarget,
        media: MediaFile | None,
    ) -> PublishResult: ...
