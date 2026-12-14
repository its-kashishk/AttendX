"""In-memory login rate limiter (single-process local deployment).

After LOGIN_MAX_FAILURES failed attempts for the same email OR the same client
address within LOGIN_LOCKOUT_MINUTES, further attempts are refused with 429
until the window passes. Restarting the backend clears the counters.
"""
import threading
import time
from collections import defaultdict, deque

from app.core.config import get_settings

_lock = threading.Lock()
_failures: dict[str, deque] = defaultdict(deque)


def _window() -> float:
    return get_settings().LOGIN_LOCKOUT_MINUTES * 60


def _prune(key: str, now: float):
    q = _failures[key]
    while q and now - q[0] > _window():
        q.popleft()


def retry_after(keys: list[str]) -> int:
    now = time.monotonic()
    limit = get_settings().LOGIN_MAX_FAILURES
    with _lock:
        worst = 0
        for k in keys:
            _prune(k, now)
            q = _failures[k]
            if len(q) >= limit:
                worst = max(worst, int(_window() - (now - q[0])) + 1)
        return worst


def record_failure(keys: list[str]):
    now = time.monotonic()
    with _lock:
        for k in keys:
            _failures[k].append(now)


def clear(keys: list[str]):
    with _lock:
        for k in keys:
            _failures.pop(k, None)


def reset_all():
    with _lock:
        _failures.clear()
