"""In-memory login throttle (sliding window over failed attempts).

Two limits are checked before the password is verified:
  - per (client IP, username): stops guessing against one account
  - per client IP: stops one client spraying many usernames
Only failed attempts are counted, and requests rejected with 429 are not counted,
so a blocked client does not extend its own lockout. A successful login clears the
(IP, username) counter.

State lives in process memory: it resets on restart and is not shared between
workers. Use a shared store (for example Redis) if you run more than one worker.
The client IP is taken from the socket; X-Forwarded-For is not trusted.
"""
import math
import time
from collections import deque


MAX_TRACKED_KEYS = 10_000


class LoginThrottle:
    def __init__(self, window: int, max_per_user: int, max_per_ip: int, clock=time.monotonic):
        self.window = window
        self.max_per_user = max_per_user
        self.max_per_ip = max_per_ip
        self._clock = clock
        self._fails = {}  # key -> deque of failure timestamps

    def _prune(self, key, now):
        q = self._fails.get(key)
        if q is None:
            return None
        while q and now - q[0] >= self.window:
            q.popleft()
        if not q:
            del self._fails[key]
            return None
        return q

    def _retry_after(self, key, limit, now):
        q = self._prune(key, now)
        if q is not None and len(q) >= limit:
            return math.ceil(self.window - (now - q[0]))
        return 0

    def retry_after(self, ip: str, username: str) -> int:
        """Seconds the client must wait, or 0 if the attempt may proceed."""
        now = self._clock()
        return max(
            self._retry_after(("user", ip, username), self.max_per_user, now),
            self._retry_after(("ip", ip), self.max_per_ip, now),
        )

    def record_failure(self, ip: str, username: str) -> None:
        now = self._clock()
        if len(self._fails) > MAX_TRACKED_KEYS:  # bound memory under username spraying
            for key in list(self._fails):
                self._prune(key, now)
        for key in (("user", ip, username), ("ip", ip)):
            self._fails.setdefault(key, deque()).append(now)

    def record_success(self, ip: str, username: str) -> None:
        self._fails.pop(("user", ip, username), None)
