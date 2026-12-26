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


class SignupThrottle:
    """How many staff-account requests one client address may make per window.

    Unlike the login throttle this counts every request that gets past the "sign-up is open" check,
    refused or accepted: otherwise trying login IDs to see which exist (each refusal says "in use")
    would cost nothing. Requests rejected with 429 are not counted. max_per_ip = 0 turns it off.
    Memory only, like the login throttle: it resets on restart and is per worker.
    """

    def __init__(self, window: int, max_per_ip: int, clock=time.monotonic):
        self.window = window
        self.max_per_ip = max_per_ip
        self._clock = clock
        self._hits = {}  # ip -> deque of request timestamps

    def _prune(self, ip, now):
        q = self._hits.get(ip)
        if q is None:
            return None
        while q and now - q[0] >= self.window:
            q.popleft()
        if not q:
            del self._hits[ip]
            return None
        return q

    def retry_after(self, ip: str) -> int:
        """Seconds the client must wait, or 0 if the request may proceed."""
        if self.max_per_ip <= 0:
            return 0
        now = self._clock()
        q = self._prune(ip, now)
        if q is not None and len(q) >= self.max_per_ip:
            return math.ceil(self.window - (now - q[0]))
        return 0

    def record(self, ip: str) -> None:
        now = self._clock()
        if len(self._hits) > MAX_TRACKED_KEYS:  # bound memory under address spraying
            for key in list(self._hits):
                self._prune(key, now)
        self._hits.setdefault(ip, deque()).append(now)
