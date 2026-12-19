"""Plain-data views of a habit's history, used by the ``get_history`` action."""

from datetime import date
from typing import Any

from .dates import day_key
from .models import Habit
from .schedule import is_done, is_numeric, is_skip, is_slip, value_on


def entry_type(h: Habit, day: date) -> str:
    """``slip`` (bad habit), ``rest``, ``done`` or ``partial`` (numeric amount below the target)."""
    if h.kind == "bad":
        return "slip"
    if is_skip(h, day):
        return "rest"
    return "done" if is_done(h, day) else "partial"


def history_entries(
    h: Habit, start: date | None = None, end: date | None = None
) -> list[dict[str, Any]]:
    """Logged days between ``start`` and ``end`` (both inclusive, both optional), oldest first.

    Each item has ``day`` (ISO) and ``type``; ``value`` for amounts of numeric habits, and
    ``trigger``, ``note`` and ``at`` (ISO) when set.
    """
    items: list[dict[str, Any]] = []
    for day in sorted(h.entries):
        if (start is not None and day < start) or (end is not None and day > end):
            continue
        entry = h.entries[day]
        item: dict[str, Any] = {"day": day_key(day), "type": entry_type(h, day)}
        if is_numeric(h) and not is_skip(h, day):
            item["value"] = value_on(h, day)
        if is_slip(h, day):
            if entry.trigger:
                item["trigger"] = entry.trigger
            if entry.note:
                item["note"] = entry.note
        if entry.at is not None:
            item["at"] = entry.at.isoformat()
        items.append(item)
    return items
