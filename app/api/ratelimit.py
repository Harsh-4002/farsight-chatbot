"""PROTECT: in-memory sliding-window rate limit per client (one process; use Redis if scaled out)."""
import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, limit: int, window_s: float = 60.0):
        self.limit = limit
        self.window_s = window_s
        self.hits: dict[str, deque[float]] = {}
        self.lock = threading.Lock()                # sync endpoints run in a thread pool

    def check(self, key: str) -> float:
        """Record a request. Returns 0 if allowed, else seconds until the next one is allowed."""
        now = time.monotonic()
        with self.lock:
            hits = self.hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window_s:   # forget requests outside the window
                hits.popleft()
            if len(hits) >= self.limit:
                return hits[0] + self.window_s - now
            hits.append(now)
            if len(self.hits) > 10_000:             # don't grow forever with many one-off IPs
                self.hits = {k: v for k, v in self.hits.items() if v}
            return 0.0
