"""Buttons per habit: done / rest / +1 / undo (good) and slipped / undo (bad)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    ACTION_DONE,
    ACTION_REST,
    ACTION_SLIP,
    ACTION_UNDO,
    ACTION_VALUE,
    SUBENTRY_HABIT,
)
from .entity import TrackSinceHabitEntity
from .logic.models import Habit
from .logic.mutations import add_one, mark_done, mark_rest, mark_slip, undo_day
from .logic.schedule import is_numeric
from .runtime import TrackSinceConfigEntry, TrackSinceRuntime

PARALLEL_UPDATES = 0

type Mutation = Callable[[Habit, date, datetime], Habit]


@dataclass(frozen=True, kw_only=True)
class HabitButtonDescription(ButtonEntityDescription):
    """A button that applies ``mutate(habit, today, now)`` to its habit."""

    mutate: Mutation
    action: str


_DONE = HabitButtonDescription(
    key="done", translation_key="done", mutate=mark_done, action=ACTION_DONE
)
_REST = HabitButtonDescription(
    key="rest",
    translation_key="rest",
    mutate=lambda habit, today, now: mark_rest(habit, today),
    action=ACTION_REST,
)
_PLUS_ONE = HabitButtonDescription(
    key="plus_one", translation_key="plus_one", mutate=add_one, action=ACTION_VALUE
)
_UNDO = HabitButtonDescription(
    key="undo_today", translation_key="undo_today", mutate=undo_day, action=ACTION_UNDO
)
_SLIPPED = HabitButtonDescription(
    key="slipped", translation_key="slipped", mutate=mark_slip, action=ACTION_SLIP
)


def habit_button_descriptions(habit: Habit) -> list[HabitButtonDescription]:
    """Good: done, rest, (+1 when numeric), undo. Bad: slipped, undo."""
    if habit.kind == "bad":
        return [_SLIPPED, _UNDO]
    descriptions = [_DONE, _REST]
    if is_numeric(habit):
        descriptions.append(_PLUS_ONE)
    descriptions.append(_UNDO)
    return descriptions


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrackSinceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the buttons of every active habit."""
    runtime = entry.runtime_data
    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_HABIT:
            continue
        habit = runtime.habits[subentry.subentry_id]
        if habit.archived:
            continue
        async_add_entities(
            [
                TrackSinceHabitButton(runtime, subentry.subentry_id, description)
                for description in habit_button_descriptions(habit)
            ],
            config_subentry_id=subentry.subentry_id,
        )


class TrackSinceHabitButton(TrackSinceHabitEntity, ButtonEntity):
    """Logs something for today on one habit."""

    entity_description: HabitButtonDescription

    def __init__(
        self,
        runtime: TrackSinceRuntime,
        subentry_id: str,
        description: HabitButtonDescription,
    ) -> None:
        super().__init__(runtime, subentry_id, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        runtime = self.runtime
        now = runtime.now()
        runtime.async_update_habit(
            self.subentry_id,
            lambda habit: self.entity_description.mutate(habit, now.date(), now),
            action=self.entity_description.action,
            day=now.date(),
        )
