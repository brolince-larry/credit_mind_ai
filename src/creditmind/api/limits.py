"""Request limits per caller, kept in memory, so they apply to one server process."""
import time
from collections import defaultdict, deque


class RateLimiter:

    def __init__(self, limit: int, seconds: int, clock=time.monotonic):
        self.limit = limit
        self.seconds = seconds
        self.clock = clock
        self._seen: dict[str, deque] = defaultdict(deque)

    def retry_after(self, caller: str) -> int:
        """0 if the request may proceed, otherwise how many seconds to wait."""
        now = self.clock()
        if len(self._seen) > 10_000:  # forget quiet callers, so memory stays bounded
            for key in [k for k, v in self._seen.items() if not v or v[-1] <= now - self.seconds]:
                del self._seen[key]
        times = self._seen[caller]
        while times and times[0] <= now - self.seconds:
            times.popleft()
        if len(times) >= self.limit:
            return int(times[0] + self.seconds - now) + 1
        times.append(now)
        return 0
