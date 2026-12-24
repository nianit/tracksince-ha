"""Reminders: scheduled, actionable phone notifications for one person.

For every habit with reminder times the notifier keeps ONE timer, for the next upcoming reminder
(``logic.reminders.next_reminder``). When it fires the habit is checked again: if it was handled
in the meantime nothing is sent. Then the next reminder is scheduled. Everything is rescheduled
when a habit changes, at midnight (both through the runtime listeners) and when the entry reloads.

Notifications go through the legacy ``notify.mobile_app_<device>`` services, because
``notify.send_message`` drops ``data.actions``. Button taps arrive as the
``mobile_app_notification_action`` event; the button ids are ``TRACKSINCE_<ACTION>_<habit>_<day>``
(see ``logic.reminders``), so taps from other integrations are ignored and stale taps are safe.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.event import async_call_later, async_track_point_in_time
from homeassistant.util import slugify

from .const import (
    ACTION_DONE,
    ACTION_REST,
    ACTION_SLIP,
    ACTION_VALUE,
    CONF_CELEBRATE_MILESTONES,
    CONF_NOTIFICATIONS_ENABLED,
    EVENT_LOGGED,
    EVENT_MILESTONE,
)
from .logic.milestones import milestone_message
from .logic.models import Habit
from .logic.mutations import add_one, mark_done, mark_rest, mark_slip
from .logic.reminders import (
    Lang,
    action_id,
    is_due_now,
    next_reminder,
    notification_content,
    parse_action_id,
)
from .logic.schedule import can_log, is_numeric
from .runtime import TrackSinceRuntime

_LOGGER = logging.getLogger(__name__)

MOBILE_APP_DOMAIN = "mobile_app"
MOBILE_APP_ACTION_EVENT = "mobile_app_notification_action"
SNOOZE_DELAY = timedelta(hours=1)

NOTIFICATION_GROUP = "tracksince"
NOTIFICATION_CHANNEL = "TrackSince"
CLEAR_MESSAGE = "clear_notification"

# Button ids (the ACTION part of ``TRACKSINCE_<ACTION>_<habit>_<day>``).
BTN_DONE = "DONE"
BTN_REST = "REST"
BTN_SNOOZE = "SNOOZE"
BTN_PLUS = "PLUS"
BTN_CLEAN = "CLEAN"
BTN_SLIP = "SLIP"

# Button texts. A plain dict (not HA translations): the texts are sent to the phone as they are,
# in the language of the Home Assistant instance, and this keeps them independent of the frontend.
BUTTON_TITLES: dict[Lang, dict[str, str]] = {
    "en": {
        BTN_DONE: "Done",
        BTN_REST: "Rest",
        BTN_SNOOZE: "Snooze 1 h",
        BTN_PLUS: "+1",
        BTN_CLEAN: "Still clean ✓",
        BTN_SLIP: "Slipped",
    },
    "sv": {
        BTN_DONE: "Klar",
        BTN_REST: "Vilodag",
        BTN_SNOOZE: "Snooza 1 h",
        BTN_PLUS: "+1",
        BTN_CLEAN: "Inget återfall ✓",
        BTN_SLIP: "Återfall",
    },
}


def language_of(hass: HomeAssistant) -> Lang:
    """Swedish for any ``sv`` language setting, English otherwise."""
    return "sv" if (hass.config.language or "").lower().startswith("sv") else "en"


def button_ids(habit: Habit) -> list[str]:
    """The (at most three, the Android limit) buttons of a habit's notification."""
    if habit.kind == "bad":
        return [BTN_CLEAN, BTN_SLIP, BTN_SNOOZE]
    if is_numeric(habit):
        return [BTN_PLUS, BTN_DONE, BTN_SNOOZE]
    return [BTN_DONE, BTN_REST, BTN_SNOOZE]


def notification_tag(habit_id: str) -> str:
    return f"tracksince_{habit_id}"


def milestone_tag(habit_id: str) -> str:
    return f"tracksince_milestone_{habit_id}"


class TrackSinceNotifier:
    """Schedules and sends the reminders of one person and handles the button taps."""

    def __init__(self, runtime: TrackSinceRuntime) -> None:
        self.runtime = runtime
        self.hass = runtime.hass
        self._timers: dict[str, CALLBACK_TYPE] = {}
        self._snoozes: dict[str, CALLBACK_TYPE] = {}
        self._unsubs: list[Callable[[], None]] = []
        self._warned_no_device = False

    # ---------- Life cycle ----------

    @callback
    def async_start(self) -> None:
        self._unsubs = [
            self.runtime.async_add_listener(self._async_reschedule),
            self.hass.bus.async_listen(MOBILE_APP_ACTION_EVENT, self._async_handle_action),
            self.hass.bus.async_listen(EVENT_LOGGED, self._async_handle_logged),
            self.hass.bus.async_listen(EVENT_MILESTONE, self._async_handle_milestone),
        ]
        self._async_reschedule()

    @callback
    def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs = []
        for timer in (*self._timers.values(), *self._snoozes.values()):
            timer()
        self._timers.clear()
        self._snoozes.clear()

    @property
    def enabled(self) -> bool:
        return bool(self.runtime.entry.options.get(CONF_NOTIFICATIONS_ENABLED, True))

    @property
    def celebrate(self) -> bool:
        return bool(self.runtime.entry.options.get(CONF_CELEBRATE_MILESTONES, True))

    # ---------- Devices ----------

    @callback
    def notify_services(self) -> list[str]:
        """Names of the ``notify.mobile_app_*`` services of the person's chosen phones.

        A chosen device is a device of the ``mobile_app`` integration. Its notify service is
        ``mobile_app_`` + the slug of the ``device_name`` stored in its config entry (the way
        Home Assistant names the legacy notify targets). Phones whose service is not registered
        (yet) are left out.
        """
        registry = dr.async_get(self.hass)
        services: list[str] = []
        for device_id in self.runtime.notify_device_ids:
            device = registry.async_get(device_id)
            if device is None:
                continue
            for entry_id in device.config_entries:
                config_entry = self.hass.config_entries.async_get_entry(entry_id)
                if config_entry is None or config_entry.domain != MOBILE_APP_DOMAIN:
                    continue
                device_name = config_entry.data.get("device_name")
                if not device_name:
                    continue
                service = slugify(f"{MOBILE_APP_DOMAIN}_{device_name}")
                if service not in services and self.hass.services.has_service("notify", service):
                    services.append(service)
        return services

    @callback
    def _async_send(self, data: dict[str, Any], message: str, title: str | None = None) -> bool:
        """Send to every resolved phone. Returns False (and warns once) when there is none."""
        services = self.notify_services()
        if not services:
            if not self._warned_no_device:
                self._warned_no_device = True
                _LOGGER.warning(
                    "No mobile app notify service found for %s: choose phones in the TrackSince "
                    "options and check that the Companion app is set up",
                    self.runtime.name,
                )
            return False
        payload: dict[str, Any] = {"message": message, "data": data}
        if title is not None:
            payload["title"] = title
        for service in services:
            self.hass.async_create_task(
                self.hass.services.async_call("notify", service, payload, blocking=False),
                f"tracksince notify {service}",
            )
        return True

    # ---------- Scheduling ----------

    @callback
    def _async_reschedule(self) -> None:
        """Cancel the timers and schedule the next reminder of every habit."""
        for timer in self._timers.values():
            timer()
        self._timers.clear()
        if not self.enabled:
            return
        now = self.runtime.now()
        for habit_id, habit in self.runtime.habits.items():
            when = next_reminder(habit, now)
            if when is None:
                continue
            self._timers[habit_id] = async_track_point_in_time(
                self.hass, self._make_fire(habit_id, when), when
            )

    def _make_fire(self, habit_id: str, when: datetime) -> Callable[[datetime], None]:
        @callback
        def fire(_now: datetime) -> None:
            self._timers.pop(habit_id, None)
            habit = self.runtime.habits.get(habit_id)
            now = self.runtime.now()
            if habit is not None and is_due_now(habit, now):
                self._async_send_reminder(habit, now, when)
            self._async_reschedule_habit(habit_id)

        return fire

    @callback
    def _async_reschedule_habit(self, habit_id: str) -> None:
        habit = self.runtime.habits.get(habit_id)
        if habit is None or not self.enabled:
            return
        when = next_reminder(habit, self.runtime.now())
        if when is not None:
            self._timers[habit_id] = async_track_point_in_time(
                self.hass, self._make_fire(habit_id, when), when
            )

    # ---------- Sending ----------

    @callback
    def _async_send_reminder(self, habit: Habit, now: datetime, when: datetime) -> None:
        """Send the reminder notification (with its buttons) for ``habit``."""
        today = now.date()
        lang = language_of(self.hass)
        title, body = notification_content(habit, when, today, lang)
        titles = BUTTON_TITLES[lang]
        data: dict[str, Any] = {
            "tag": notification_tag(habit.id),
            "group": NOTIFICATION_GROUP,
            "channel": NOTIFICATION_CHANNEL,
            "actions": [
                {"action": action_id(button, habit.id, today), "title": titles[button]}
                for button in button_ids(habit)
            ],
        }
        self._async_send(data, body, title)

    @callback
    def _async_clear(self, habit_id: str) -> None:
        """Remove the habit's notification from the phones."""
        self._async_send({"tag": notification_tag(habit_id)}, CLEAR_MESSAGE)

    # ---------- Logged by any route: clear ----------

    @callback
    def _async_handle_logged(self, event: Event) -> None:
        """A habit was logged by any route: clear its reminder once none is needed."""
        data = event.data
        if data.get("entry_id") != self.runtime.entry.entry_id:
            return
        habit_id = data.get("habit_id")
        if (
            data.get("day") != self.runtime.today().isoformat()
            or habit_id not in self.runtime.habits
        ):
            return
        # A partial amount (3/8) or an undo leaves the habit due: keep the reminder and snooze.
        if is_due_now(self.runtime.habits[habit_id], self.runtime.now()):
            return
        if (snooze := self._snoozes.pop(habit_id, None)) is not None:
            snooze()
        if self.notify_services():
            self._async_clear(habit_id)

    # ---------- Milestones: celebrate ----------

    @callback
    def _async_handle_milestone(self, event: Event) -> None:
        """Send a plain notification (no buttons) for a new milestone, if enabled.

        Several levels reached at once (a new habit with days already clean) share one tag, so
        the phone ends up showing the highest level.
        """
        data = event.data
        if data.get("entry_id") != self.runtime.entry.entry_id:
            return
        if not (self.enabled and self.celebrate):
            return
        habit = self.runtime.habits.get(data.get("habit_id", ""))
        level = data.get("level")
        if habit is None or not isinstance(level, int):
            return
        data_out: dict[str, Any] = {
            "tag": milestone_tag(habit.id),
            "group": NOTIFICATION_GROUP,
            "channel": NOTIFICATION_CHANNEL,
        }
        self._async_send(data_out, milestone_message(habit, level, language_of(self.hass)))

    # ---------- Button taps ----------

    @callback
    def _async_handle_action(self, event: Event) -> None:
        """Handle a tap on a TrackSince notification button.

        Taps from other integrations, other habits (they belong to another person's runtime) and
        malformed ids are ignored. A tap on a stale notification (an earlier day) still logs
        Done, Rest and Slipped for the day the notification was about, if that day can be
        logged; +1 and Snooze are ignored then, because they only make sense for today.
        """
        parsed = parse_action_id(event.data.get("action"))
        if parsed is None:
            return
        button, habit_id, day = parsed
        habit = self.runtime.habits.get(habit_id)
        if habit is None:
            return
        now = self.runtime.now()
        today = now.date()
        stale = day != today

        if button == BTN_SNOOZE:
            if not stale:
                self._async_snooze(habit_id)
            return
        if button == BTN_CLEAN:
            return  # Acknowledged: nothing to log.
        if not can_log(habit, day, today):
            return

        if button == BTN_DONE and habit.kind == "good":
            self.runtime.async_update_habit(
                habit_id, lambda h: mark_done(h, day, now), action=ACTION_DONE, day=day
            )
        elif button == BTN_REST and habit.kind == "good":
            self.runtime.async_update_habit(
                habit_id, lambda h: mark_rest(h, day), action=ACTION_REST, day=day
            )
        elif button == BTN_PLUS and not stale and is_numeric(habit):
            self.runtime.async_update_habit(
                habit_id, lambda h: add_one(h, day, now), action=ACTION_VALUE, day=day
            )
        elif button == BTN_SLIP and habit.kind == "bad":
            self.runtime.async_update_habit(
                habit_id, lambda h: mark_slip(h, day, now), action=ACTION_SLIP, day=day
            )

    @callback
    def _async_snooze(self, habit_id: str) -> None:
        """Send the reminder again in one hour, if the habit is still due then."""
        if (previous := self._snoozes.pop(habit_id, None)) is not None:
            previous()

        @callback
        def again(_now: datetime) -> None:
            self._snoozes.pop(habit_id, None)
            habit = self.runtime.habits.get(habit_id)
            now = self.runtime.now()
            if habit is not None and is_due_now(habit, now):
                self._async_send_reminder(habit, now, now)

        self._snoozes[habit_id] = async_call_later(self.hass, SNOOZE_DELAY, again)
