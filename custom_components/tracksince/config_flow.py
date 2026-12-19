"""Config flow for TrackSince.

* One config entry per person (name, optional ``person`` entity, phones to notify).
* One config subentry per habit, created and edited with :class:`HabitSubentryFlow`.

The subentry data is the habit *definition* in the format of ``logic.models.definition_to_dict``,
so the rules of the habit (schedule, points, reminders, ...) are never described twice.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import time, timedelta
from typing import Any

import probatio
from homeassistant.config_entries import (
    SOURCE_USER,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    DeviceSelector,
    DeviceSelectorConfig,
    EntitySelector,
    EntitySelectorConfig,
    IconSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TimeSelector,
)
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify

from .const import (
    CONF_CELEBRATE_MILESTONES,
    CONF_NAME,
    CONF_NOTIFICATIONS_ENABLED,
    CONF_NOTIFY_DEVICES,
    CONF_PERSON,
    DOMAIN,
    SUBENTRY_HABIT,
)
from .logic.models import (
    DEFAULT_ICON,
    Habit,
    IntervalSchedule,
    PerWeekSchedule,
    Schedule,
    WeekdaysSchedule,
    definition_to_dict,
    habit_from_dicts,
    schedule_to_dict,
)

CONF_KIND = "kind"
CONF_ICON = "icon"
CONF_POINTS = "points"
CONF_CATEGORY = "category"
CONF_ARCHIVED = "archived"
CONF_SCHEDULE_TYPE = "schedule_type"
CONF_EVERY = "every"
CONF_DAYS = "days"
CONF_TIMES = "times"
CONF_TARGET = "target"
CONF_UNIT = "unit"
CONF_CLEAN_DAYS = "clean_days"
CONF_REASON = "reason"
CONF_COST_PER_DAY = "cost_per_day"
CONF_MINUTES_PER_DAY = "minutes_per_day"

GOOD_REMINDER_KEYS = ("reminder_1", "reminder_2", "reminder_3")
BAD_REMINDER_KEYS = ("reminder_1",)

KINDS = ["good", "bad"]
SCHEDULE_TYPES = ["interval", "weekdays", "per_week"]
# Selector values are strings: "0" = Monday ... "6" = Sunday (translated in the selector strings).
WEEKDAYS = [str(day) for day in range(7)]


def _number(
    minimum: float, maximum: float, step: float | str = 1, *, unit: str | None = None
) -> NumberSelector:
    config = NumberSelectorConfig(min=minimum, max=maximum, step=step, mode=NumberSelectorMode.BOX)
    if unit is not None:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


def _select(options: list[str], translation_key: str, *, multiple: bool = False) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=options,
            multiple=multiple,
            mode=SelectSelectorMode.LIST,
            translation_key=translation_key,
        )
    )


def _settings_fields() -> dict[Any, Any]:
    """Fields shared by the person step and the options flow."""
    return {
        probatio.Optional(CONF_PERSON): EntitySelector(EntitySelectorConfig(domain="person")),
        probatio.Optional(CONF_NOTIFY_DEVICES): DeviceSelector(
            DeviceSelectorConfig(integration="mobile_app", multiple=True)
        ),
    }


def _settings_from_input(user_input: dict[str, Any]) -> dict[str, Any]:
    """The person settings stored in the entry options (no ``person`` key when it is empty)."""
    options: dict[str, Any] = {CONF_NOTIFY_DEVICES: list(user_input.get(CONF_NOTIFY_DEVICES, []))}
    if person := user_input.get(CONF_PERSON):
        options[CONF_PERSON] = person
    return options


class TrackSinceConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a person. The person then adds their habits as subentries."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "name_required"
            else:
                await self.async_set_unique_id(slugify(name))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=name,
                    data={CONF_NAME: name},
                    options=_settings_from_input(user_input),
                )

        schema = probatio.Schema({probatio.Required(CONF_NAME): str, **_settings_fields()})
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> TrackSinceOptionsFlow:
        return TrackSinceOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SUBENTRY_HABIT: HabitSubentryFlow}


class TrackSinceOptionsFlow(OptionsFlow):
    """Change the linked ``person`` entity, the phones and whether reminders are sent."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            options = _settings_from_input(user_input)
            options[CONF_NOTIFICATIONS_ENABLED] = bool(
                user_input.get(CONF_NOTIFICATIONS_ENABLED, True)
            )
            options[CONF_CELEBRATE_MILESTONES] = bool(
                user_input.get(CONF_CELEBRATE_MILESTONES, True)
            )
            return self.async_create_entry(data=options)

        schema = probatio.Schema(
            {
                **_settings_fields(),
                probatio.Optional(CONF_NOTIFICATIONS_ENABLED, default=True): BooleanSelector(),
                probatio.Optional(CONF_CELEBRATE_MILESTONES, default=True): BooleanSelector(),
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, self.config_entry.options),
        )


class HabitSubentryFlow(ConfigSubentryFlow):
    """Add or edit a habit.

    Good habit: basics -> schedule type -> (every | weekdays | times per week) -> details.
    Bad habit:  basics -> details.
    Editing keeps the start date, the order and the history, and cannot change the kind.
    """

    def __init__(self) -> None:
        self._kind = "good"
        # Raw values collected from the steps so far.
        self._input: dict[str, Any] = {}
        # The habit being edited (definition only); None when adding.
        self._existing: Habit | None = None

    @property
    def _is_new(self) -> bool:
        return self.source == SOURCE_USER

    # ---------- Entry points ----------

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        return await self._async_basics("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if self._existing is None:
            subentry = self._get_reconfigure_subentry()
            self._existing = habit_from_dicts(subentry.subentry_id, dict(subentry.data))
            self._kind = self._existing.kind
        return await self._async_basics("reconfigure", user_input)

    # ---------- Step 1: basics ----------

    async def _async_basics(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "name_required"
            elif self._name_taken(name):
                errors[CONF_NAME] = "name_exists"
            else:
                self._input.update(user_input)
                self._input[CONF_NAME] = name
                if self._is_new:
                    self._kind = user_input[CONF_KIND]
                if self._kind == "good":
                    return await self.async_step_schedule()
                return await self.async_step_bad_details()

        fields: dict[Any, Any] = {}
        if self._is_new:
            fields[probatio.Required(CONF_KIND, default="good")] = _select(KINDS, "habit_kind")
        fields[probatio.Required(CONF_NAME)] = str
        fields[probatio.Optional(CONF_ICON)] = IconSelector()
        fields[probatio.Required(CONF_POINTS, default=1)] = _number(1, 100)
        fields[probatio.Optional(CONF_CATEGORY)] = str
        if not self._is_new:
            fields[probatio.Optional(CONF_ARCHIVED, default=False)] = BooleanSelector()

        suggested = user_input
        if suggested is None and self._existing is not None:
            suggested = {
                CONF_NAME: self._existing.name,
                CONF_ICON: self._existing.icon,
                CONF_POINTS: self._existing.points,
                CONF_CATEGORY: self._existing.category,
                CONF_ARCHIVED: self._existing.archived,
            }
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(probatio.Schema(fields), suggested),
            errors=errors,
        )

    def _name_taken(self, name: str) -> bool:
        """Is another habit of this person already using this name (compared as a slug)?"""
        own_id = self._existing.id if self._existing is not None else None
        slug = slugify(name)
        return any(
            subentry.unique_id == slug and subentry.subentry_id != own_id
            for subentry in self._get_entry().subentries.values()
            if subentry.subentry_type == SUBENTRY_HABIT
        )

    # ---------- Good habit: schedule ----------

    async def async_step_schedule(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            schedule_type = user_input[CONF_SCHEDULE_TYPE]
            if schedule_type == "weekdays":
                return await self.async_step_weekdays()
            if schedule_type == "per_week":
                return await self.async_step_per_week()
            return await self.async_step_interval()

        suggested = None
        if self._existing is not None:
            suggested = {CONF_SCHEDULE_TYPE: schedule_to_dict(self._existing.schedule)["type"]}
        schema = probatio.Schema(
            {
                probatio.Required(CONF_SCHEDULE_TYPE, default="interval"): _select(
                    SCHEDULE_TYPES, "schedule_type"
                )
            }
        )
        return self.async_show_form(
            step_id="schedule",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
        )

    async def async_step_interval(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            self._input[CONF_SCHEDULE_TYPE] = "interval"
            self._input["schedule"] = IntervalSchedule(every=int(user_input[CONF_EVERY]))
            return await self.async_step_good_details()

        suggested = None
        if self._existing is not None and isinstance(self._existing.schedule, IntervalSchedule):
            suggested = {CONF_EVERY: self._existing.schedule.every}
        schema = probatio.Schema({probatio.Required(CONF_EVERY, default=1): _number(1, 365)})
        return self.async_show_form(
            step_id="interval",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
        )

    async def async_step_weekdays(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            days = tuple(sorted({int(day) for day in user_input[CONF_DAYS]}))
            if not days:
                errors[CONF_DAYS] = "no_weekdays"
            else:
                self._input["schedule"] = WeekdaysSchedule(days=days)
                return await self.async_step_good_details()

        suggested = user_input
        if (
            suggested is None
            and self._existing is not None
            and isinstance(self._existing.schedule, WeekdaysSchedule)
        ):
            suggested = {CONF_DAYS: [str(day) for day in self._existing.schedule.days]}
        schema = probatio.Schema(
            {probatio.Required(CONF_DAYS): _select(WEEKDAYS, "weekday", multiple=True)}
        )
        return self.async_show_form(
            step_id="weekdays",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_per_week(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            self._input["schedule"] = PerWeekSchedule(times=int(user_input[CONF_TIMES]))
            return await self.async_step_good_details()

        suggested = None
        if self._existing is not None and isinstance(self._existing.schedule, PerWeekSchedule):
            suggested = {CONF_TIMES: self._existing.schedule.times}
        schema = probatio.Schema({probatio.Required(CONF_TIMES, default=1): _number(1, 7)})
        return self.async_show_form(
            step_id="per_week",
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
        )

    # ---------- Good habit: goal and reminders ----------

    async def async_step_good_details(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_UNIT, "").strip() and not user_input.get(CONF_TARGET):
                errors[CONF_UNIT] = "unit_needs_target"
            else:
                self._input.update(user_input)
                self._input["reminders"] = _parse_reminders(user_input, GOOD_REMINDER_KEYS)
                return self._async_finish()

        fields: dict[Any, Any] = {
            probatio.Optional(CONF_TARGET): _number(1, 100000),
            probatio.Optional(CONF_UNIT): str,
        }
        for key in GOOD_REMINDER_KEYS:
            fields[probatio.Optional(key)] = TimeSelector()

        suggested = user_input
        if suggested is None and self._existing is not None:
            suggested = {
                CONF_TARGET: self._existing.target,
                CONF_UNIT: self._existing.unit,
                **_reminder_suggestions(self._existing.reminders, GOOD_REMINDER_KEYS),
            }
        return self.async_show_form(
            step_id="good_details",
            data_schema=self.add_suggested_values_to_schema(probatio.Schema(fields), suggested),
            errors=errors,
        )

    # ---------- Bad habit: start, reason, cost and reminder ----------

    async def async_step_bad_details(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        if user_input is not None:
            self._input.update(user_input)
            self._input["reminders"] = _parse_reminders(user_input, BAD_REMINDER_KEYS)
            return self._async_finish()

        fields: dict[Any, Any] = {}
        if self._is_new:
            fields[probatio.Required(CONF_CLEAN_DAYS, default=0)] = _number(0, 36500)
        fields[probatio.Optional(CONF_REASON)] = TextSelector(TextSelectorConfig(multiline=True))
        fields[probatio.Optional(CONF_COST_PER_DAY)] = _number(0, 1000000, "any")
        fields[probatio.Optional(CONF_MINUTES_PER_DAY)] = _number(0, 1440, "any")
        for key in BAD_REMINDER_KEYS:
            fields[probatio.Optional(key)] = TimeSelector()

        suggested = None
        if self._existing is not None:
            suggested = {
                CONF_REASON: self._existing.reason,
                CONF_COST_PER_DAY: self._existing.cost_per_day,
                CONF_MINUTES_PER_DAY: self._existing.minutes_per_day,
                **_reminder_suggestions(self._existing.reminders, BAD_REMINDER_KEYS),
            }
        return self.async_show_form(
            step_id="bad_details",
            data_schema=self.add_suggested_values_to_schema(probatio.Schema(fields), suggested),
        )

    # ---------- Finish ----------

    def _async_finish(self) -> SubentryFlowResult:
        """Build the habit definition from the collected input and save it."""
        habit = self._build_habit()
        data = definition_to_dict(habit)
        unique_id = slugify(habit.name)
        if self._existing is None:
            return self.async_create_entry(title=habit.name, data=data, unique_id=unique_id)
        return self.async_update_and_abort(
            self._get_entry(),
            self._get_reconfigure_subentry(),
            title=habit.name,
            unique_id=unique_id,
            data=data,
        )

    def _build_habit(self) -> Habit:
        values = self._input
        if self._existing is not None:
            base = self._existing
        else:
            today = dt_util.now().date()
            clean_days = int(values.get(CONF_CLEAN_DAYS, 0)) if self._kind == "bad" else 0
            habit_count = len(self._get_entry().get_subentries_of_type(SUBENTRY_HABIT))
            base = Habit(
                id="",
                kind="good" if self._kind == "good" else "bad",
                name="",
                start=today - timedelta(days=clean_days),
                order=habit_count,
            )

        changes: dict[str, Any] = {
            "name": values[CONF_NAME],
            "icon": values.get(CONF_ICON) or DEFAULT_ICON,
            "points": int(values[CONF_POINTS]),
            "category": (values.get(CONF_CATEGORY) or "").strip() or None,
            "archived": bool(values.get(CONF_ARCHIVED, False)),
            "reminders": values["reminders"],
        }
        if self._kind == "good":
            schedule: Schedule = values["schedule"]
            target = int(values[CONF_TARGET]) if values.get(CONF_TARGET) else None
            unit = (values.get(CONF_UNIT) or "").strip() or None
            # A habit without a target has no unit.
            changes.update(schedule=schedule, target=target, unit=unit if target else None)
        else:
            cost = values.get(CONF_COST_PER_DAY)
            minutes = values.get(CONF_MINUTES_PER_DAY)
            changes.update(
                reason=(values.get(CONF_REASON) or "").strip() or None,
                cost_per_day=None if cost is None else float(cost),
                minutes_per_day=None if minutes is None else float(minutes),
            )
        return replace(base, **changes)


def _parse_reminders(user_input: dict[str, Any], keys: tuple[str, ...]) -> list[time]:
    """Reminder times from the optional time fields: sorted, without duplicates or seconds."""
    found: set[time] = set()
    for key in keys:
        if value := user_input.get(key):
            parsed = time.fromisoformat(value)
            found.add(time(parsed.hour, parsed.minute))
    return sorted(found)


def _reminder_suggestions(reminders: list[time], keys: tuple[str, ...]) -> dict[str, str]:
    """Pre-fill the reminder fields with the existing times (the time selector uses HH:MM:SS)."""
    return {key: value.strftime("%H:%M:%S") for key, value in zip(keys, reminders, strict=False)}
