from __future__ import annotations

import time
from typing import Callable, TypeVar

T = TypeVar("T")


class TimeBudgetExhausted(RuntimeError):
    pass


def budget_deadline(seconds: float | None) -> float | None:
    """A collector killed by the post-close stage timeout writes no manifest, so the next attempt
    refetches every scope. With a budget it stops starting scopes in time to write one instead."""
    if seconds is None:
        return None
    if seconds <= 0:
        raise ValueError("--time-budget must be positive")
    return time.monotonic() + seconds


def within_budget(deadline: float | None, fetch: Callable[..., T], *args: object) -> T:
    """Run one scope's fetch unless the budget is spent; a spent scope fails and is resumed later.
    The monotonic clock is system-wide, so the check also holds in process-pool workers."""
    if deadline is not None and time.monotonic() >= deadline:
        raise TimeBudgetExhausted("not fetched: collector time budget reached")
    return fetch(*args)
