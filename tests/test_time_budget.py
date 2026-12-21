from __future__ import annotations

import pytest

from fintech_quant.data.time_budget import TimeBudgetExhausted, budget_deadline, within_budget


def test_no_budget_always_fetches() -> None:
    assert within_budget(budget_deadline(None), lambda value: value * 2, 21) == 42


def test_spent_budget_fails_the_scope_without_fetching() -> None:
    calls: list[int] = []

    with pytest.raises(TimeBudgetExhausted, match="time budget"):
        within_budget(budget_deadline(1e-9), calls.append, 1)

    assert calls == []


def test_budget_must_be_positive() -> None:
    with pytest.raises(ValueError):
        budget_deadline(0)
