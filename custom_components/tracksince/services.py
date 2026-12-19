"""TrackSince actions: log, rest, slip, undo, add_value and get_history.

Every action targets one or more habits, given as the habit's device or any of its entities
(``device_id`` / ``entity_id``). Targets are resolved to ``(runtime, habit id)`` through the device
and entity registries; anything that is not a TrackSince habit raises a translated
``ServiceValidationError``. All targets are validated before any of them is changed.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

import probatio
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import service
from homeassistant.helpers.target import TargetSelection

from .const import (
    ACTION_DONE,
    ACTION_REST,
    ACTION_SLIP,
    ACTION_UNDO,
    ACTION_VALUE,
    DOMAIN,
)
from .logic.history import history_entries
from .logic.milestones import current_run
from .logic.models import Habit
from .logic.mutations import mark_done, mark_rest, record_slip, undo_day
from .logic.schedule import add_value, can_log, days_since, is_numeric, set_value
from .logic.scoring import habit_score
from .logic.streaks import best_run, best_streak
from .runtime import TrackSinceRuntime
from .sensor import habit_status

SERVICE_LOG = "log"
SERVICE_REST = "rest"
SERVICE_SLIP = "slip"
SERVICE_UNDO = "undo"
SERVICE_ADD_VALUE = "add_value"
SERVICE_GET_HISTORY = "get_history"

ATTR_DAY = "day"
ATTR_VALUE = "value"
ATTR_AMOUNT = "amount"
ATTR_TRIGGER = "trigger"
ATTR_NOTE = "note"
ATTR_START = "start"
ATTR_END = "end"

_AMOUNT_LIMIT = 100_000


def _schema(fields: dict[Any, Any]) -> probatio.Schema:
    """Target keys (device, entity, area ...) plus the action's own fields."""
    return probatio.Schema({**cv.TARGET_SERVICE_FIELDS, **fields})


_DAY_FIELD = {probatio.Optional(ATTR_DAY): cv.date}

LOG_SCHEMA = _schema(
    {
        **_DAY_FIELD,
        probatio.Optional(ATTR_VALUE): probatio.All(
            probatio.Coerce(float), probatio.Range(min=0, max=_AMOUNT_LIMIT)
        ),
    }
)
REST_SCHEMA = _schema(_DAY_FIELD)
SLIP_SCHEMA = _schema(
    {
        **_DAY_FIELD,
        probatio.Optional(ATTR_TRIGGER): cv.string,
        probatio.Optional(ATTR_NOTE): cv.string,
    }
)
UNDO_SCHEMA = _schema(_DAY_FIELD)
ADD_VALUE_SCHEMA = _schema(
    {
        **_DAY_FIELD,
        probatio.Optional(ATTR_AMOUNT, default=1): probatio.All(
            probatio.Coerce(float), probatio.Range(min=-_AMOUNT_LIMIT, max=_AMOUNT_LIMIT)
        ),
    }
)
GET_HISTORY_SCHEMA = _schema(
    {probatio.Optional(ATTR_START): cv.date, probatio.Optional(ATTR_END): cv.date}
)


@dataclass(frozen=True)
class _Target:
    """One targeted habit."""

    runtime: TrackSinceRuntime
    habit_id: str

    @property
    def habit(self) -> Habit:
        return self.runtime.habits[self.habit_id]


def _error(key: str, **placeholders: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders or None,
    )


@callback
def _resolve_targets(hass: HomeAssistant, call: ServiceCall) -> list[_Target]:
    """The habits addressed by the call's device and entity targets."""
    selection = TargetSelection(call.data)
    found: dict[tuple[str, str], _Target] = {}

    def add(entry_id: str | None, habit_id: str | None, label: str) -> None:
        if entry_id is None:
            raise _error("target_not_a_habit", target=label)
        entry = service.async_get_config_entry(hass, DOMAIN, entry_id)
        runtime: TrackSinceRuntime = entry.runtime_data
        habit = runtime.habits.get(habit_id or "")
        if habit is None:
            raise _error("target_not_a_habit", target=label)
        if habit.archived:
            raise _error("habit_not_found", habit=habit.name)
        found[(entry.entry_id, habit.id)] = _Target(runtime, habit.id)

    for device_id in sorted(selection.device_ids):
        device, entry = service.async_get_device_and_config_entry(hass, DOMAIN, device_id)
        habit_id = next((ident for domain, ident in device.identifiers if domain == DOMAIN), None)
        add(entry.entry_id, habit_id, device.name_by_user or device.name or device_id)

    registry = er.async_get(hass)
    for entity_id in sorted(selection.entity_ids):
        entity = registry.async_get(entity_id)
        if entity is None or entity.platform != DOMAIN:
            raise _error("target_not_a_habit", target=entity_id)
        add(entity.config_entry_id, entity.config_subentry_id, entity_id)

    if not found:
        raise _error("target_required")
    return list(found.values())


def _check_day(habit: Habit, day: date, today: date) -> None:
    """Days must not be in the future; bad habits cannot be logged before they started."""
    if day > today:
        raise _error("day_in_future", day=day.isoformat())
    if not can_log(habit, day, today):
        raise _error(
            "day_before_start", habit=habit.name, day=day.isoformat(), start=habit.start.isoformat()
        )


def _require_kind(habit: Habit, kind: str, action: str) -> None:
    if habit.kind != kind:
        raise _error(f"{kind}_habits_only", habit=habit.name, action=action)


def _require_numeric(habit: Habit) -> None:
    if not is_numeric(habit):
        raise _error("not_numeric", habit=habit.name)


async def _async_apply(
    hass: HomeAssistant,
    call: ServiceCall,
    kind: str | None,
    prepare: Callable[[Habit, date, TrackSinceRuntime], Callable[[Habit], Habit]],
    action: str,
) -> None:
    """Validate every target, then change each one.

    ``prepare(habit, day, runtime)`` raises for an invalid habit and returns the pure mutation.
    """
    targets = _resolve_targets(hass, call)
    plans = []
    for target in targets:
        habit, runtime = target.habit, target.runtime
        today = runtime.today()
        day: date = call.data.get(ATTR_DAY) or today
        if kind is not None:
            _require_kind(habit, kind, call.service)
        _check_day(habit, day, today)
        plans.append((target, day, prepare(habit, day, runtime)))

    for target, day, mutate in plans:
        target.runtime.async_update_habit(target.habit_id, mutate, action=action, day=day)


async def _async_log(call: ServiceCall) -> None:
    value = call.data.get(ATTR_VALUE)

    def prepare(habit: Habit, day: date, runtime: TrackSinceRuntime) -> Callable[[Habit], Habit]:
        now = runtime.now()
        if value is None:
            return lambda h: mark_done(h, day, now)
        _require_numeric(habit)
        return lambda h: set_value(h, day, value, now)

    await _async_apply(
        call.hass,
        call,
        "good",
        prepare,
        ACTION_DONE if value is None else ACTION_VALUE,
    )


async def _async_rest(call: ServiceCall) -> None:
    def prepare(habit: Habit, day: date, runtime: TrackSinceRuntime) -> Callable[[Habit], Habit]:
        return lambda h: mark_rest(h, day)

    await _async_apply(call.hass, call, "good", prepare, ACTION_REST)


async def _async_slip(call: ServiceCall) -> None:
    trigger = call.data.get(ATTR_TRIGGER)
    note = call.data.get(ATTR_NOTE)

    def prepare(habit: Habit, day: date, runtime: TrackSinceRuntime) -> Callable[[Habit], Habit]:
        now = runtime.now()
        return lambda h: record_slip(h, day, now, trigger, note)

    await _async_apply(call.hass, call, "bad", prepare, ACTION_SLIP)


async def _async_undo(call: ServiceCall) -> None:
    def prepare(habit: Habit, day: date, runtime: TrackSinceRuntime) -> Callable[[Habit], Habit]:
        now = runtime.now()
        return lambda h: undo_day(h, day, now)

    await _async_apply(call.hass, call, None, prepare, ACTION_UNDO)


async def _async_add_value(call: ServiceCall) -> None:
    amount = call.data[ATTR_AMOUNT]

    def prepare(habit: Habit, day: date, runtime: TrackSinceRuntime) -> Callable[[Habit], Habit]:
        _require_numeric(habit)
        now = runtime.now()
        return lambda h: add_value(h, day, amount, now)

    await _async_apply(call.hass, call, "good", prepare, ACTION_VALUE)


async def _async_get_history(call: ServiceCall) -> ServiceResponse:
    start: date | None = call.data.get(ATTR_START)
    end: date | None = call.data.get(ATTR_END)
    if start is not None and end is not None and start > end:
        raise _error("invalid_range")

    response: dict[str, Any] = {}
    for target in _resolve_targets(call.hass, call):
        habit, runtime = target.habit, target.runtime
        today = runtime.today()
        response[habit.id] = {
            "person": runtime.name,
            "name": habit.name,
            "kind": habit.kind,
            "days_since": days_since(habit, today),
            "status": habit_status(habit, today),
            "current_run": current_run(habit, today),
            "best": best_streak(habit, today) if habit.kind == "good" else best_run(habit, today),
            "points": habit_score(habit, today),
            "entries": history_entries(habit, start, end),
        }
    return response


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the TrackSince actions."""
    for name, handler, schema in (
        (SERVICE_LOG, _async_log, LOG_SCHEMA),
        (SERVICE_REST, _async_rest, REST_SCHEMA),
        (SERVICE_SLIP, _async_slip, SLIP_SCHEMA),
        (SERVICE_UNDO, _async_undo, UNDO_SCHEMA),
        (SERVICE_ADD_VALUE, _async_add_value, ADD_VALUE_SCHEMA),
    ):
        hass.services.async_register(DOMAIN, name, handler, schema=schema)
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET_HISTORY,
        _async_get_history,
        schema=GET_HISTORY_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
