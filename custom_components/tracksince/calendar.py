"""The person's history calendar: every done, rest and slip day of every habit as an all-day event.

* ``✓ <habit>``  a day a good habit was done (a numeric habit only when its target was reached)
* ``💤 <habit>`` a rest day of a good habit
* ``✕ <habit>``  a slip of a bad habit; the description holds the trigger and note

The calendar shows history only, so its ``event`` (the "next event" that sets the state) is always
``None`` and the entity is always ``off``. Archived habits keep their history in the calendar.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .entity import TrackSincePersonEntity
from .logic.format import progress_text
from .logic.models import Habit
from .logic.schedule import is_done, is_numeric, is_skip
from .runtime import TrackSinceConfigEntry, TrackSinceRuntime

PARALLEL_UPDATES = 0

DONE_MARK = "✓"
REST_MARK = "💤"
SLIP_MARK = "✕"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrackSinceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the person's history calendar."""
    async_add_entities([TrackSinceHistoryCalendar(entry.runtime_data)])


def habit_events(habit: Habit, first: date, last: date) -> list[CalendarEvent]:
    """All-day events of one habit for the days ``first`` .. ``last`` (inclusive)."""
    events: list[CalendarEvent] = []
    for day, entry in habit.entries.items():
        if not first <= day <= last:
            continue
        description: str | None = None
        if habit.kind == "bad":
            mark = SLIP_MARK
            description = "\n".join(part for part in (entry.trigger, entry.note) if part) or None
        elif is_skip(habit, day):
            mark = REST_MARK
        elif is_done(habit, day):
            mark = DONE_MARK
            if is_numeric(habit):
                description = progress_text(habit, day)
            description = description or entry.note
        else:
            continue
        events.append(
            CalendarEvent(
                start=day,
                end=day + timedelta(days=1),
                summary=f"{mark} {habit.name}",
                description=description,
                uid=f"{habit.id}-{day.isoformat()}",
            )
        )
    return events


class TrackSinceHistoryCalendar(TrackSincePersonEntity, CalendarEntity):
    """History of all of the person's habits."""

    def __init__(self, runtime: TrackSinceRuntime) -> None:
        super().__init__(runtime, "history")

    @property
    def event(self) -> CalendarEvent | None:
        """History only: there is never a "next event"."""
        return None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Events of the days that overlap ``start_date`` .. ``end_date`` (end is exclusive)."""
        start = dt_util.as_local(start_date)
        end = dt_util.as_local(end_date)
        first = start.date()
        # An end at exactly midnight does not include that day.
        last = end.date() if end.time() > time.min else end.date() - timedelta(days=1)

        events: list[CalendarEvent] = []
        for habit in self.runtime.habits.values():
            events.extend(habit_events(habit, first, last))
        events.sort(key=lambda event: (event.start, event.summary))
        return events
