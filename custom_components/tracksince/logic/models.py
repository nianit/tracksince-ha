"""Data model for habits plus conversion to and from plain JSON-compatible dicts.

Everything here is pure Python. Habits are immutable (frozen dataclasses); logic functions that
"change" a habit return a new object via :func:`dataclasses.replace`.

Storage split used by the integration:

* the *definition* (name, schedule, points, ...) lives in config subentry data,
* the *history* (entries and earned milestones) lives in the Store.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any, Literal

HabitKind = Literal["good", "bad"]

DEFAULT_ICON = "mdi:checkbox-marked-circle-outline"


@dataclass(frozen=True, slots=True)
class IntervalSchedule:
    """Do it at least every ``every`` days."""

    every: int = 1


@dataclass(frozen=True, slots=True)
class WeekdaysSchedule:
    """Do it on these weekdays (0 = Monday ... 6 = Sunday)."""

    days: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class PerWeekSchedule:
    """Do it ``times`` times in each Monday-first week, on any days."""

    times: int = 1


Schedule = IntervalSchedule | WeekdaysSchedule | PerWeekSchedule


@dataclass(frozen=True, slots=True)
class Entry:
    """One logged day. For a good habit: done (or a numeric amount, or a rest day via ``skip``).

    For a bad habit: a slip, with an optional trigger and note.
    """

    value: int | None = None
    skip: bool = False
    note: str | None = None
    trigger: str | None = None
    at: datetime | None = None


@dataclass(frozen=True)
class Habit:
    """A habit.

    good: something you want to do; ``entries`` holds the days you did it.
    bad:  something you want to avoid; ``entries`` holds the days you slipped.
    Both show the days since the last entry (or since ``start``).
    """

    id: str
    kind: HabitKind
    name: str
    start: date
    icon: str = DEFAULT_ICON
    points: int = 1
    schedule: Schedule = field(default_factory=IntervalSchedule)
    entries: dict[date, Entry] = field(default_factory=dict)
    target: int | None = None
    unit: str | None = None
    archived: bool = False
    order: int = 0
    category: str | None = None
    reason: str | None = None
    cost_per_day: float | None = None
    minutes_per_day: float | None = None
    reminders: list[time] = field(default_factory=list)
    milestones: dict[int, date] = field(default_factory=dict)


# ---------- Schedule <-> dict ----------


def schedule_to_dict(schedule: Schedule) -> dict[str, Any]:
    if isinstance(schedule, IntervalSchedule):
        return {"type": "interval", "every": schedule.every}
    if isinstance(schedule, WeekdaysSchedule):
        return {"type": "weekdays", "days": sorted(schedule.days)}
    return {"type": "per_week", "times": schedule.times}


def schedule_from_dict(data: dict[str, Any]) -> Schedule:
    kind = data.get("type")
    if kind == "interval":
        return IntervalSchedule(every=int(data["every"]))
    if kind == "weekdays":
        return WeekdaysSchedule(days=tuple(sorted({int(d) for d in data["days"]})))
    if kind == "per_week":
        return PerWeekSchedule(times=int(data["times"]))
    raise ValueError(f"Unknown schedule type: {kind!r}")


# ---------- Entry / history <-> dict ----------


def entry_to_dict(entry: Entry) -> dict[str, Any]:
    """Only set fields are written (a plain tick becomes ``{}``)."""
    out: dict[str, Any] = {}
    if entry.value is not None:
        out["value"] = entry.value
    if entry.skip:
        out["skip"] = True
    if entry.note:
        out["note"] = entry.note
    if entry.trigger:
        out["trigger"] = entry.trigger
    if entry.at is not None:
        out["at"] = entry.at.isoformat()
    return out


def entry_from_dict(data: dict[str, Any]) -> Entry:
    value = data.get("value")
    at = data.get("at")
    return Entry(
        value=None if value is None else int(value),
        skip=bool(data.get("skip", False)),
        note=data.get("note"),
        trigger=data.get("trigger"),
        at=None if at is None else datetime.fromisoformat(at),
    )


def history_to_dict(habit: Habit) -> dict[str, Any]:
    """``{"entries": {"YYYY-MM-DD": {...}}, "milestones": {"7": "YYYY-MM-DD"}}``."""
    return {
        "entries": {d.isoformat(): entry_to_dict(habit.entries[d]) for d in sorted(habit.entries)},
        "milestones": {
            str(level): habit.milestones[level].isoformat() for level in sorted(habit.milestones)
        },
    }


def history_from_dict(data: dict[str, Any]) -> tuple[dict[date, Entry], dict[int, date]]:
    entries = {
        date.fromisoformat(k): entry_from_dict(v) for k, v in data.get("entries", {}).items()
    }
    milestones = {
        int(level): date.fromisoformat(day) for level, day in data.get("milestones", {}).items()
    }
    return entries, milestones


# ---------- Definition <-> dict ----------


def definition_to_dict(habit: Habit) -> dict[str, Any]:
    """The habit without history, JSON-compatible (for config subentry data)."""
    out: dict[str, Any] = {
        "kind": habit.kind,
        "name": habit.name,
        "icon": habit.icon,
        "points": habit.points,
        "start": habit.start.isoformat(),
        "schedule": schedule_to_dict(habit.schedule),
        "archived": habit.archived,
        "order": habit.order,
        "reminders": [t.strftime("%H:%M") for t in habit.reminders],
    }
    optional: dict[str, Any] = {
        "target": habit.target,
        "unit": habit.unit,
        "category": habit.category,
        "reason": habit.reason,
        "cost_per_day": habit.cost_per_day,
        "minutes_per_day": habit.minutes_per_day,
    }
    out.update({k: v for k, v in optional.items() if v is not None})
    return out


def habit_from_dicts(
    habit_id: str,
    definition: dict[str, Any],
    history: dict[str, Any] | None = None,
) -> Habit:
    """Build a habit from subentry data and (optionally) its stored history.

    A habit without a target has no unit (the numeric fields go together).
    """
    kind = definition["kind"]
    if kind not in ("good", "bad"):
        raise ValueError(f"Unknown habit kind: {kind!r}")
    target = definition.get("target")
    target = int(target) if target else None
    entries, milestones = history_from_dict(history or {})
    cost = definition.get("cost_per_day")
    minutes = definition.get("minutes_per_day")
    return Habit(
        id=habit_id,
        kind=kind,
        name=definition["name"],
        start=date.fromisoformat(definition["start"]),
        icon=definition.get("icon", DEFAULT_ICON),
        points=int(definition.get("points", 1)),
        schedule=schedule_from_dict(definition.get("schedule", {"type": "interval", "every": 1})),
        entries=entries,
        target=target,
        unit=(definition.get("unit") or None) if target is not None else None,
        archived=bool(definition.get("archived", False)),
        order=int(definition.get("order", 0)),
        category=definition.get("category") or None,
        reason=definition.get("reason") or None,
        cost_per_day=None if cost is None else float(cost),
        minutes_per_day=None if minutes is None else float(minutes),
        reminders=[time.fromisoformat(t) for t in definition.get("reminders", [])],
        milestones=milestones,
    )
