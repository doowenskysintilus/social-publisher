from __future__ import annotations

import random
from datetime import timedelta

from app.models.mixins import utc_now


class RetryPolicy:
    def __init__(self, *, base_seconds: int = 5, maximum_seconds: int = 3600, jitter: float = 0.2) -> None:
        self.base_seconds = base_seconds
        self.maximum_seconds = maximum_seconds
        self.jitter = jitter

    def next_at(self, retry_number: int, retry_after: int | None = None):
        exponential = min(self.maximum_seconds, self.base_seconds * (2 ** max(0, retry_number - 1)))
        delay = exponential * (1 + random.uniform(0, self.jitter))
        if retry_after is not None:
            delay = max(delay, min(retry_after, 86400))
        return utc_now() + timedelta(seconds=delay)
