"""In-memory question limits for the web page. They reset when the server restarts."""

import time
from collections import defaultdict, deque
from collections.abc import Callable
from threading import Lock


class QuestionLimiter:
    def __init__(
        self, per_minute: int, per_day: int, clock: Callable[[], float] = time.time
    ) -> None:
        self._per_minute, self._per_day, self._clock = per_minute, per_day, clock
        self._recent: defaultdict[str, deque[float]] = defaultdict(deque)
        self._day, self._today = 0, 0
        self._lock = Lock()

    def allow(self, visitor: str) -> bool:
        """Count one question, unless the visitor or the whole site is over its limit."""
        with self._lock:
            now = self._clock()
            if (day := int(now // 86400)) != self._day:
                self._day, self._today = day, 0
                self._recent.clear()  # also forgets visitor addresses
            recent = self._recent[visitor]
            while recent and now - recent[0] >= 60:
                recent.popleft()
            if len(recent) >= self._per_minute or self._today >= self._per_day:
                return False
            recent.append(now)
            self._today += 1
            return True
