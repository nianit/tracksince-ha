"""Shared helpers for the logic tests (the Jest suites' ``make``/``ago`` equivalents)."""

from collections.abc import Iterable
from datetime import date, datetime, timedelta

from custom_components.tracksince.logic.models import Entry, Habit, IntervalSchedule, Schedule

# 2026-10-07 is a Wednesday; its week runs Mon 2026-10-05 .. Sun 2026-10-11 (the Jest fake time).
TODAY = date(2026, 10, 7)
NOW = datetime(2026, 10, 7, 12, 0)


def ago(n: int) -> date:
    return TODAY - timedelta(days=n)


def as_day(value: int | date) -> date:
    """An int means "n days ago"; a date is used as is."""
    return value if isinstance(value, date) else ago(value)


def make_habit(
    *,
    log: Iterable[int | date] = (),
    skip: Iterable[int | date] = (),
    every: int = 1,
    schedule: Schedule | None = None,
    **over: object,
) -> Habit:
    """A habit with plain-tick entries on ``log`` days and rest days on ``skip`` days."""
    entries: dict[date, Entry] = {as_day(d): Entry() for d in log}
    entries.update({as_day(d): Entry(skip=True) for d in skip})
    fields: dict[str, object] = {
        "id": "h1",
        "kind": "good",
        "name": "Test",
        "icon": "mdi:check",
        "points": 10,
        "start": ago(30),
        "schedule": schedule or IntervalSchedule(every),
        "entries": entries,
        "order": 0,
        "reminders": [],
        "milestones": {},
    }
    fields.update(over)
    return Habit(**fields)  # type: ignore[arg-type]
