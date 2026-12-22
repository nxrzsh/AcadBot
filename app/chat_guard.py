"""Per-student limits on the chat: one question at a time, and a cap per minute.

Every chat message costs money at the AI provider, so a student (or a script holding a student's
token) must not be able to fire them off without limit. Both checks live in process memory: they
reset on restart and are not shared between workers. The shipped Docker setup runs one worker.
"""
import math
import time
from collections import deque

WINDOW_SECONDS = 60


class ChatBusy(Exception):
    """This student already has a question being answered."""


class ChatRateLimited(Exception):
    def __init__(self, retry_after: int):
        super().__init__(f"retry after {retry_after}s")
        self.retry_after = retry_after


class ChatGuard:
    def __init__(self, per_minute: int, clock=time.monotonic):
        self.per_minute = per_minute  # 0 turns the limit off
        self._clock = clock
        self._sent: dict[int, deque] = {}
        self._in_flight: set[int] = set()

    def begin(self, user_id: int) -> None:
        """Call before asking the provider; pair it with end() in a finally block.

        Raises ChatBusy or ChatRateLimited. A refused attempt is not counted.
        """
        if user_id in self._in_flight:
            raise ChatBusy()
        now = self._clock()
        self._forget_idle(now)
        if self.per_minute:
            sent = self._sent.setdefault(user_id, deque())
            if len(sent) >= self.per_minute:
                raise ChatRateLimited(math.ceil(WINDOW_SECONDS - (now - sent[0])))
            sent.append(now)
        self._in_flight.add(user_id)

    def end(self, user_id: int) -> None:
        self._in_flight.discard(user_id)

    def is_busy(self, user_id: int) -> bool:
        return user_id in self._in_flight

    def tracked(self) -> int:
        return len(self._sent)

    def _forget_idle(self, now: float) -> None:
        for user_id in list(self._sent):
            sent = self._sent[user_id]
            while sent and now - sent[0] >= WINDOW_SECONDS:
                sent.popleft()
            if not sent:
                del self._sent[user_id]
