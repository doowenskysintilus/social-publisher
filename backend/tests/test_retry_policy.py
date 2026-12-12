from __future__ import annotations

from app.models.mixins import utc_now
from app.services.retry_policy import RetryPolicy


def test_backoff_grows_and_respects_retry_after(app):
    policy = RetryPolicy(base_seconds=5, maximum_seconds=60, jitter=0)
    first = policy.next_at(1)
    second = policy.next_at(2)
    capped = policy.next_at(10)
    assert 4.9 <= (first - utc_now()).total_seconds() <= 5.2
    assert 9.9 <= (second - utc_now()).total_seconds() <= 10.2
    assert 59.9 <= (capped - utc_now()).total_seconds() <= 60.2
    delayed = policy.next_at(1, retry_after=120)
    assert 119.9 <= (delayed - utc_now()).total_seconds() <= 120.2
