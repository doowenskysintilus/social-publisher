from __future__ import annotations

from typing import Any

import httpx
from flask import current_app

from app.utils.errors import ExternalAPIError


class OfficialHTTPClient:
    """Small injectable HTTP transport. Redirects are never followed automatically."""

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        timeout = kwargs.pop("timeout", None) or current_app.config["HTTP_TIMEOUT_SECONDS"]
        headers = kwargs.pop("headers", {}) or {}
        headers.setdefault("Accept", "application/json")
        headers.setdefault("User-Agent", "SocialPublisher/1.0")
        try:
            if self._client is not None:
                return self._client.request(
                    method,
                    url,
                    timeout=timeout,
                    follow_redirects=False,
                    headers=headers,
                    **kwargs,
                )
            with httpx.Client(follow_redirects=False, timeout=timeout) as client:
                return client.request(method, url, headers=headers, **kwargs)
        except httpx.TimeoutException as exc:
            raise ExternalAPIError(
                "The official platform API timed out.",
                code="PLATFORM_TIMEOUT",
                status_code=504,
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise ExternalAPIError(
                "The official platform API could not be reached.",
                code="PLATFORM_NETWORK_ERROR",
                status_code=502,
                retryable=True,
            ) from exc

    @staticmethod
    def json(response: httpx.Response) -> dict[str, Any]:
        try:
            payload = response.json()
        except ValueError as exc:
            raise ExternalAPIError(
                "The platform returned an invalid JSON response.",
                code="INVALID_PLATFORM_RESPONSE",
                status_code=502,
                retryable=response.status_code >= 500,
            ) from exc
        if not isinstance(payload, dict):
            raise ExternalAPIError(
                "The platform returned an unexpected response shape.",
                code="INVALID_PLATFORM_RESPONSE",
                status_code=502,
            )
        return payload
