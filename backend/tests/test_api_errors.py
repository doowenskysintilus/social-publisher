from __future__ import annotations

import httpx
import pytest

from app.platforms.base.errors import raise_for_platform_error
from app.utils.errors import ExternalAPIError, ValidationError


def response(status: int):
    return httpx.Response(status, request=httpx.Request("GET", "https://api.example.test"), headers={"Retry-After": "30"}, json={"error": {"code": "test"}})


def test_rate_limit_is_transient_and_keeps_retry_after(app):
    with pytest.raises(ExternalAPIError) as error:
        raise_for_platform_error(response(429), {"error": {"code": "rate"}}, "meta")
    assert error.value.retryable is True
    assert error.value.retry_after == 30


def test_client_error_is_permanent_validation(app):
    with pytest.raises(ValidationError) as error:
        raise_for_platform_error(response(400), {"error": {"code": "bad"}}, "meta")
    assert error.value.retryable is False
