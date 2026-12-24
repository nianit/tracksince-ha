"""The person's "Today" to-do list: the good habits that belong on today's checklist.

Items are the person's non-archived good habits that are due, overdue, done or rested today
(``logic.schedule.is_on_today``). Checking an item logs it for today (a numeric habit gets its full
target); unchecking puts back what was there before, or removes today's entry. Items cannot be
created, renamed or deleted: habits are managed under the integration's *Add habit* / *Edit habit*.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import ACTION_DONE, ACTION_UNDO, DOMAIN
from .entity import TrackSincePersonEntity, language_of
from .logic.format import progress_text, status_text
from .logic.models import Entry, Habit
from .logic.mutations import mark_done, undo_day
from .logic.schedule import is_done, is_numeric, is_on_today, is_skip
from .logic.scoring import sort_by_attention
from .runtime import TrackSinceConfigEntry, TrackSinceRuntime

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrackSinceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the person's Today list."""
    async_add_entities([TrackSinceTodayList(entry.runtime_data)])


class TrackSinceTodayList(TrackSincePersonEntity, TodoListEntity):
    """Today's checklist; the only supported change is checking or unchecking an item."""

    _attr_supported_features = TodoListEntityFeature.UPDATE_TODO_ITEM

    def __init__(self, runtime: TrackSinceRuntime) -> None:
        super().__init__(runtime, "today")
        # What the day held before an item was checked, by habit id.
        # shortcut: forgotten on restart, store it if anyone misses it
        self._before_check: dict[str, tuple[date, Entry | None]] = {}

    async def async_added_to_hass(self) -> None:
        self._refresh_items()
        await super().async_added_to_hass()

    @callback
    def _handle_runtime_update(self) -> None:
        self._refresh_items()
        super()._handle_runtime_update()

    def _refresh_items(self) -> None:
        today = self.today
        habits = [
            habit
            for habit in self.runtime.habits.values()
            if not habit.archived and is_on_today(habit, today)
        ]
        self._attr_todo_items = [self._item(habit) for habit in sort_by_attention(habits, today)]

    def _item(self, habit: Habit) -> TodoItem:
        today = self.today
        summary = habit.name
        if is_numeric(habit):
            summary = f"{habit.name} ({progress_text(habit, today)})"
        handled = is_done(habit, today) or is_skip(habit, today)
        return TodoItem(
            uid=habit.id,
            summary=summary,
            status=TodoItemStatus.COMPLETED if handled else TodoItemStatus.NEEDS_ACTION,
            description=status_text(habit, today, language_of(self.hass)),
        )

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Check (log today) or uncheck (back to what today held before) a habit."""
        habit = self.runtime.habits.get(item.uid or "")
        if habit is None or habit.archived:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="habit_not_found",
                translation_placeholders={"habit": item.summary or item.uid or ""},
            )
        now = self.runtime.now()
        today = now.date()
        if item.status == TodoItemStatus.COMPLETED:
            if not (is_done(habit, today) or is_skip(habit, today)):
                self._before_check[habit.id] = (today, habit.entries.get(today))
            self.runtime.async_update_habit(
                habit.id,
                lambda h: mark_done(h, today, now),
                action=ACTION_DONE,
                day=today,
            )
        elif item.status == TodoItemStatus.NEEDS_ACTION:
            day, entry = self._before_check.pop(habit.id, (None, None))
            restore = entry if day == today and is_done(habit, today) else None
            self.runtime.async_update_habit(
                habit.id,
                lambda h: (
                    undo_day(h, today, now)
                    if restore is None
                    else replace(h, entries={**h.entries, today: restore})
                ),
                action=ACTION_UNDO,
                day=today,
            )
