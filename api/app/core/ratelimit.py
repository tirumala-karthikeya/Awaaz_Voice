"""Small in-process sliding-window limiter.

Used for the paid AI step (cost protection per user). The BFF limits per IP.
One process only: with several API workers, move this to Redis.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, status


class SlidingWindow:
    def __init__(self, limit: int, seconds: float):
        self.limit, self.seconds = limit, seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - self.seconds:
                q.popleft()
            if len(q) >= self.limit:
                retry = int(self.seconds - (now - q[0])) + 1
                raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                                    f"Too many requests. Try again in {retry} seconds.",
                                    headers={"Retry-After": str(retry)})
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


# AI extraction: 20 turns a minute per user is plenty for a real conversation.
ai_turns = SlidingWindow(limit=20, seconds=60)
# Typed questions in Ask (one AI call each) and AI-drafted summaries (one larger call each).
asks = SlidingWindow(limit=20, seconds=60)
summary_drafts = SlidingWindow(limit=6, seconds=60)

# Reading questions aloud during a call: a few per turn at most.
tts_calls = SlidingWindow(limit=40, seconds=60)

# Phone + PIN sign-in, per phone number, on top of the account lock after 5 wrong PINs:
# slows anyone trying many numbers from one place (the BFF also limits per IP).
pin_logins = SlidingWindow(limit=10, seconds=15 * 60)

# Starting a live call: each one holds a seat on the LiveKit server and an agent worker.
call_starts = SlidingWindow(limit=6, seconds=60)
