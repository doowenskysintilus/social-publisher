from __future__ import annotations

from typing import Any
from urllib.parse import quote

from flask import current_app

from app.platforms.base.errors import raise_for_platform_error
from app.platforms.base.http_client import OfficialHTTPClient
from app.utils.errors import ConfigurationError, ExternalAPIError, ValidationError


class MetaGraphClient:
    def __init__(self, http: OfficialHTTPClient) -> None:
        self.http = http

    @property
    def version(self) -> str:
        value = current_app.config.get("META_GRAPH_API_VERSION", "")
        if not value:
            raise ConfigurationError("META_GRAPH_API_VERSION must name a currently supported Graph API version.")
        if not value.startswith("v") or len(value) > 10:
            raise ConfigurationError("META_GRAPH_API_VERSION has an invalid format (for example v27.0).")
        return value

    def url(self, path: str, *, host: str = "graph.facebook.com", versioned: bool = True) -> str:
        clean_path = path.lstrip("/")
        prefix = f"/{self.version}/" if versioned else "/"
        return f"https://{host}{prefix}{quote(clean_path, safe='/:') }"

    def request(self, method: str, path: str, *, token: str | None = None, host: str = "graph.facebook.com", versioned: bool = True, **kwargs: Any):
        headers = kwargs.pop("headers", {}) or {}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        response = self.http.request(method, self.url(path, host=host, versioned=versioned), headers=headers, **kwargs)
        payload = self.http.json(response) if response.content else {}
        raise_for_platform_error(response, payload, "meta")
        if isinstance(payload.get("error"), dict) and method.upper() != "GET":
            raise_for_platform_error(_SyntheticResponse(response, 400), payload, "meta")
        return payload


class _SyntheticResponse:
    """Preserve headers while normalizing an API-level error in an HTTP 200 response."""

    def __init__(self, response, status_code: int) -> None:
        self.status_code = status_code
        self.headers = response.headers
        self.content = response.content
