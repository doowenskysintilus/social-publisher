from __future__ import annotations

import pytest

from app.extensions import db
from app.models import MediaType, PublicationTarget
from app.platforms.tiktok.connector import TikTokConnector
from app.platforms.youtube.connector import YouTubeConnector
from app.platforms.instagram.connector import InstagramConnector
from app.utils.errors import ValidationError


def test_tiktok_requires_private_before_audit(app, account, image_media):
    target = PublicationTarget(social_account=account, platform="tiktok", caption="test", hashtags=[], platform_metadata={"privacy_level": "PUBLIC_TO_EVERYONE"})
    with pytest.raises(ValidationError) as error:
        TikTokConnector().validate_publication(target, image_media)
    assert error.value.code == "TIKTOK_AUDIT_REQUIRED"


def test_tiktok_chunk_ranges_follow_limits(app):
    small = TikTokConnector._chunk_ranges(4 * 1024 * 1024, TikTokConnector.chunk_size)
    assert small == [(0, 4 * 1024 * 1024)]
    size = 65 * 1024 * 1024
    ranges = TikTokConnector._chunk_ranges(size, TikTokConnector.chunk_size)
    assert ranges[0][0] == 0
    assert sum(length for _, length in ranges) == size
    assert all(5 * 1024 * 1024 <= length <= 64 * 1024 * 1024 for _, length in ranges[:-1])
    assert ranges[-1][1] <= 128 * 1024 * 1024


def test_instagram_rejects_non_jpeg_images(app, account, image_media):
    image_media.mime_type = "image/png"
    target = PublicationTarget(social_account=account, platform="instagram", caption="test", hashtags=[], platform_metadata={})
    with pytest.raises(ValidationError):
        InstagramConnector().validate_publication(target, image_media)


def test_youtube_requires_video_and_title(app, account, image_media):
    target = PublicationTarget(social_account=account, platform="youtube", caption="", title=None, description="", hashtags=[], platform_metadata={"privacyStatus": "private"})
    with pytest.raises(ValidationError):
        YouTubeConnector().validate_publication(target, image_media)
