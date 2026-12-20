"""Minimal in-memory rate limiter (per process). Enough to slow down password guessing on a
small self-hosted instance; a reverse proxy should do the real work (see README)."""

import time
from collections import defaultdict, deque
from threading import Lock

MAX_KEYS = 10_000  # bounds memory when a client sends many distinct keys


class RateLimiter:
    def __init__(self, max_events: int, window_seconds: float) -> None:
        self.max_events = max_events
        self.window = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        events = self._events[key]
        while events and now - events[0] > self.window:
            events.popleft()
        if not events:
            del self._events[key]
            return deque()
        return events

    def is_limited(self, key: str) -> bool:
        with self._lock:
            return len(self._prune(key, time.monotonic())) >= self.max_events

    def hit(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._prune(key, now)
            if key not in self._events and len(self._events) >= MAX_KEYS:
                self._sweep(now)
            self._events[key].append(now)

    def _sweep(self, now: float) -> None:
        """Forget expired keys, then the least recently hit ones if still too many."""
        for key in list(self._events):
            self._prune(key, now)
        if len(self._events) >= MAX_KEYS:
            by_age = sorted(self._events, key=lambda k: self._events[k][-1])
            for key in by_age[: len(self._events) - MAX_KEYS + 1]:
                del self._events[key]

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._events.clear()
            else:
                self._events.pop(key, None)


# Failed logins: 10 per 15 minutes per (client, username).
login_failures = RateLimiter(max_events=10, window_seconds=15 * 60)
# Password reset emails: 5 per hour per client.
reset_requests = RateLimiter(max_events=5, window_seconds=3600)
# Unknown or expired personal access tokens: 10 per 15 minutes per client, like logins.
access_token_failures = RateLimiter(max_events=10, window_seconds=15 * 60)
# Requests made with one valid access token: 600 per minute, against a runaway script.
access_token_requests = RateLimiter(max_events=600, window_seconds=60)
