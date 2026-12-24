"""Sensors: per habit days since, status, streak, best, progress and points; per person score."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .const import SUBENTRY_HABIT
from .entity import TrackSinceHabitEntity, TrackSincePersonEntity, language_of
from .logic.badhabits import savings
from .logic.format import status_text
from .logic.milestones import counts_days, current_run, next_milestone
from .logic.models import Habit
from .logic.schedule import days_since, is_numeric, is_skip, status, value_on
from .logic.scoring import habit_score, level, total_score
from .logic.streaks import best_run, best_streak
from .runtime import TrackSinceConfigEntry, TrackSinceRuntime

PARALLEL_UPDATES = 0

STATUS_OPTIONS = ["ok", "due", "overdue", "slipped", "rest"]


def habit_status(habit: Habit, today: date) -> str:
    """The logic status plus ``rest`` for a good habit that has a rest day today."""
    if habit.kind == "good" and is_skip(habit, today):
        return "rest"
    return status(habit, today)


@dataclass(frozen=True, kw_only=True)
class HabitSensorDescription(SensorEntityDescription):
    """A habit sensor: ``value_fn(habit, today)`` is the state."""

    value_fn: Callable[[Habit, date], StateType]


@dataclass(frozen=True, kw_only=True)
class PersonSensorDescription(SensorEntityDescription):
    """A person sensor: ``value_fn(runtime)`` is the state."""

    value_fn: Callable[[TrackSinceRuntime], StateType]


_DAYS_SINCE = HabitSensorDescription(
    key="days_since",
    translation_key="days_since",
    native_unit_of_measurement=UnitOfTime.DAYS,
    state_class=SensorStateClass.MEASUREMENT,
    value_fn=days_since,
)
_STATUS = HabitSensorDescription(
    key="status",
    translation_key="status",
    device_class=SensorDeviceClass.ENUM,
    options=STATUS_OPTIONS,
    value_fn=habit_status,
)
_POINTS = HabitSensorDescription(
    key="points",
    translation_key="points",
    state_class=SensorStateClass.MEASUREMENT,
    value_fn=habit_score,
)
_TODAY_PROGRESS = HabitSensorDescription(
    key="today_progress",
    translation_key="today_progress",
    state_class=SensorStateClass.MEASUREMENT,
    value_fn=value_on,
)


def _days_to_next_milestone(habit: Habit, today: date) -> int | None:
    upcoming = next_milestone(habit, today)
    return None if upcoming is None else upcoming.in_days


_NEXT_MILESTONE = HabitSensorDescription(
    key="next_milestone",
    translation_key="next_milestone",
    native_unit_of_measurement=UnitOfTime.DAYS,
    state_class=SensorStateClass.MEASUREMENT,
    value_fn=_days_to_next_milestone,
)
_BADGES = HabitSensorDescription(
    key="badges",
    translation_key="badges",
    state_class=SensorStateClass.MEASUREMENT,
    value_fn=lambda habit, _today: len(habit.milestones),
)
_GOOD_ONLY = (
    HabitSensorDescription(
        key="current_streak",
        translation_key="current_streak",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=current_run,
    ),
    HabitSensorDescription(
        key="best_streak",
        translation_key="best_streak",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=best_streak,
    ),
)
_BAD_ONLY = (
    HabitSensorDescription(
        key="clean_run",
        translation_key="clean_run",
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=current_run,
    ),
    HabitSensorDescription(
        key="best_run",
        translation_key="best_run",
        native_unit_of_measurement=UnitOfTime.DAYS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=best_run,
    ),
)

_MONEY_SAVED = HabitSensorDescription(
    key="money_saved",
    translation_key="money_saved",
    device_class=SensorDeviceClass.MONETARY,
    state_class=SensorStateClass.TOTAL,
    suggested_display_precision=2,
    value_fn=lambda habit, today: savings(habit, today).money,
)
_TIME_SAVED = HabitSensorDescription(
    key="time_saved",
    translation_key="time_saved",
    device_class=SensorDeviceClass.DURATION,
    native_unit_of_measurement=UnitOfTime.MINUTES,
    suggested_unit_of_measurement=UnitOfTime.HOURS,
    state_class=SensorStateClass.TOTAL,
    value_fn=lambda habit, today: savings(habit, today).minutes,
)

PERSON_SENSORS = (
    PersonSensorDescription(
        key="total_score",
        translation_key="total_score",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda runtime: total_score(runtime.habits.values(), runtime.today()),
    ),
    PersonSensorDescription(
        key="level",
        translation_key="level",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda runtime: level(total_score(runtime.habits.values(), runtime.today())),
    ),
)


def habit_sensor_descriptions(habit: Habit) -> list[HabitSensorDescription]:
    """The sensors a habit has: good habits get streaks, bad ones clean runs, numeric a progress.

    A bad habit with a cost or time per day also gets what has been saved.
    """
    descriptions = [_DAYS_SINCE, _STATUS]
    descriptions += _GOOD_ONLY if habit.kind == "good" else _BAD_ONLY
    if is_numeric(habit):
        descriptions.append(_TODAY_PROGRESS)
    if habit.kind == "bad":
        if habit.cost_per_day:
            descriptions.append(_MONEY_SAVED)
        if habit.minutes_per_day:
            descriptions.append(_TIME_SAVED)
    descriptions += [_POINTS, _NEXT_MILESTONE, _BADGES]
    return descriptions


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TrackSinceConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the person's sensors and, per habit subentry, the habit's sensors."""
    runtime = entry.runtime_data
    async_add_entities(TrackSincePersonSensor(runtime, d) for d in PERSON_SENSORS)

    for subentry in entry.subentries.values():
        if subentry.subentry_type != SUBENTRY_HABIT:
            continue
        habit = runtime.habits[subentry.subentry_id]
        if habit.archived:
            continue
        async_add_entities(
            [
                TrackSinceHabitSensor(runtime, subentry.subentry_id, description)
                for description in habit_sensor_descriptions(habit)
            ],
            config_subentry_id=subentry.subentry_id,
        )


class TrackSinceHabitSensor(TrackSinceHabitEntity, SensorEntity):
    """A sensor of one habit."""

    entity_description: HabitSensorDescription

    def __init__(
        self,
        runtime: TrackSinceRuntime,
        subentry_id: str,
        description: HabitSensorDescription,
    ) -> None:
        super().__init__(runtime, subentry_id, description.key)
        self.entity_description = description
        habit = self.habit
        if description.key == "money_saved":
            self._attr_native_unit_of_measurement = runtime.hass.config.currency
        if description.key == "days_since":
            # The habit's own icon is the most recognisable one for its main sensor.
            self._attr_icon = habit.icon
        if description.key == "today_progress":
            # Numeric habits count in their own unit ("glasses"); a habit without a unit has none.
            self._attr_native_unit_of_measurement = habit.unit
        if description.key == "next_milestone" and not counts_days(habit):
            sv = language_of(runtime.hass) == "sv"
            self._attr_native_unit_of_measurement = "gånger" if sv else "times"

    @property
    def native_value(self) -> StateType:
        return self.entity_description.value_fn(self.habit, self.today)

    @property
    def extra_state_attributes(self) -> dict[str, str] | None:
        if self.entity_description.key != "status":
            return None
        lang = language_of(self.hass)
        return {"description": status_text(self.habit, self.today, lang)}


class TrackSincePersonSensor(TrackSincePersonEntity, SensorEntity):
    """A sensor of one person."""

    entity_description: PersonSensorDescription

    def __init__(self, runtime: TrackSinceRuntime, description: PersonSensorDescription) -> None:
        super().__init__(runtime, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> StateType:
        return self.entity_description.value_fn(self.runtime)
