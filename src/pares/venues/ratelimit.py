"""Per-endpoint token buckets.

The limit belongs to the venue, not to this process: a second run of the
collector must not be able to double the request rate. Keep one bucket per
documented endpoint family.
"""

from __future__ import annotations

import threading
import time


class TokenBucket:
    def __init__(self, capacity: int, period_s: float) -> None:
        if capacity <= 0 or period_s <= 0:
            raise ValueError("capacity and period_s must be positive")
        self.capacity = float(capacity)
        self.period_s = float(period_s)
        self._tokens = float(capacity)
        self._updated = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._updated
        if elapsed > 0:
            self._tokens = min(self.capacity, self._tokens + elapsed * self.capacity / self.period_s)
            self._updated = now

    def acquire(self, tokens: float = 1.0) -> None:
        while True:
            with self._lock:
                self._refill()
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    return
                deficit = tokens - self._tokens
                wait = deficit * self.period_s / self.capacity
            time.sleep(max(wait, 0.005))
