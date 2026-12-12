from __future__ import annotations

from app.platforms.base import BasePlatformConnector
from app.utils.errors import ValidationError


class PlatformRegistry:
    def __init__(self) -> None:
        self._connectors: dict[str, type[BasePlatformConnector]] = {}

    def register(self, connector: type[BasePlatformConnector]) -> None:
        self._connectors[connector.platform] = connector

    def get(self, platform: str) -> BasePlatformConnector:
        try:
            return self._connectors[platform]()
        except KeyError as exc:
            raise ValidationError(f"Unsupported platform: {platform}") from exc

    def names(self) -> list[str]:
        return sorted(self._connectors)


registry = PlatformRegistry()


def load_connectors() -> PlatformRegistry:
    from app.platforms.facebook.connector import FacebookConnector
    from app.platforms.instagram.connector import InstagramConnector
    from app.platforms.linkedin.connector import LinkedInConnector
    from app.platforms.tiktok.connector import TikTokConnector
    from app.platforms.youtube.connector import YouTubeConnector

    for connector in (FacebookConnector, InstagramConnector, TikTokConnector, YouTubeConnector, LinkedInConnector):
        if connector.platform not in registry._connectors:
            registry.register(connector)
    return registry
