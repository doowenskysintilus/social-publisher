from __future__ import annotations

from typing import Any

import httpx

from app.utils.errors import AuthenticationError, AuthorizationError, ExternalAPIError, ValidationError


def retry_after(response: httpx.Response) -> int | None:
    value = response.headers.get("Retry-After")
    if value and value.isdigit():
        return min(int(value), 86400)
    return None


def raise_for_platform_error(response: httpx.Response, payload: dict[str, Any], platform: str) -> None:
    if 200 <= response.status_code < 300:
        return
    message = f"{platform.title()} rejected the API request (HTTP {response.status_code})."
    retry = retry_after(response)
    if response.status_code in (401, 403):
        error = payload.get("error", {})
        code = str(error.get("code", "AUTHORIZATION_FAILED")) if isinstance(error, dict) else "AUTHORIZATION_FAILED"
        exception = AuthenticationError if response.status_code == 401 else AuthorizationError
        raise exception(message, code=f"{platform.upper()}_{code}", status_code=response.status_code)
    if response.status_code == 429:
        raise ExternalAPIError(
            f"{platform.title()} rate limit reached.",
            code="PLATFORM_RATE_LIMITED",
            status_code=429,
            retryable=True,
            retry_after=retry,
        )
    if response.status_code >= 500:
        raise ExternalAPIError(
            f"{platform.title()} is temporarily unavailable.",
            code="PLATFORM_TEMPORARY_FAILURE",
            status_code=502,
            retryable=True,
            retry_after=retry,
        )
    details = {}
    error = payload.get("error")
    if isinstance(error, dict):
        details = {
            "platform_code": str(error.get("code", error.get("type", "unknown")))[:100],
            "platform_subcode": str(error.get("error_subcode", ""))[:100],
        }
    raise ValidationError(message, code="PLATFORM_REQUEST_REJECTED", details=details)
