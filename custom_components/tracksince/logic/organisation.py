"""Ordering, archiving and categories."""

from collections.abc import Iterable
from dataclasses import replace
from typing import Literal

from .models import Habit


def order_key(h: Habit) -> tuple[int, str]:
    """Sort key: manual ``order`` ascending, then name (case-insensitive)."""
    return (h.order, h.name.casefold())


def sort_by_order(habits: Iterable[Habit]) -> list[Habit]:
    """Manual order first, then name; equal habits keep their input order (stable sort)."""
    return sorted(habits, key=order_key)


def active_habits(habits: Iterable[Habit]) -> list[Habit]:
    """Habits that are not archived, in their input order."""
    return [h for h in habits if not h.archived]


def archived_habits(habits: Iterable[Habit]) -> list[Habit]:
    """Archived habits in manual order."""
    return sort_by_order(h for h in habits if h.archived)


def categories_of(habits: Iterable[Habit]) -> list[str]:
    """Distinct non-empty categories (trimmed, case-insensitive), sorted; first spelling wins."""
    seen: dict[str, str] = {}
    for h in habits:
        c = (h.category or "").strip()
        if c and c.casefold() not in seen:
            seen[c.casefold()] = c
    return sorted(seen.values(), key=str.casefold)


def next_order(habits: Iterable[Habit]) -> int:
    """The ``order`` for a new habit so that it is placed last."""
    return max([-1, *(h.order for h in habits)]) + 1


def move_habit(habits: list[Habit], habit_id: str, direction: Literal["up", "down"]) -> list[Habit]:
    """Swap a habit with its visible (non-archived) neighbour and renumber every ``order`` 0..n-1.

    At an edge, or for an unknown id, nothing moves but the orders are still normalised.
    Returns habits in the input array order.
    """
    ordered = sort_by_order(habits)
    visible = [h for h in ordered if not h.archived]
    i = next((idx for idx, h in enumerate(visible) if h.id == habit_id), -1)
    j = i - 1 if direction == "up" else i + 1
    if i >= 0 and 0 <= j < len(visible):
        a = ordered.index(visible[i])
        b = ordered.index(visible[j])
        ordered[a], ordered[b] = ordered[b], ordered[a]
    position = {h.id: idx for idx, h in enumerate(ordered)}
    return [h if h.order == position[h.id] else replace(h, order=position[h.id]) for h in habits]
