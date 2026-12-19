"""Runtime state of one TrackSince config entry (one person).

The runtime joins the two data sources into logic ``Habit`` objects:

* definitions from the config subentries (``subentry.data``),
* history from the Store (``TrackSinceStore``).

All mutations go through :meth:`TrackSinceRuntime.async_update_habit`, which applies a pure
function from ``logic`` to a habit, awards new milestones, stores the result with a short delay
and tells the registered listeners (entities in later phases) to refresh.

Changes to the subentries (a habit added, edited or removed) or to the options reload the whole
config entry, so a runtime always sees a fixed set of habits.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .const import (
    ACTION_DONE,
    ACTION_VALUE,
    CONF_NAME,
    CONF_NOTIFY_DEVICES,
    CONF_PERSON,
    EVENT_LOGGED,
    EVENT_MILESTONE,
    MIDNIGHT_REFRESH_SECOND,
    SAVE_DELAY_SECONDS,
    SUBENTRY_HABIT,
)
from .logic.milestones import Award, award_milestones, level_bonus, milestone_label, new_awards
from .logic.models import Habit, habit_from_dicts, history_to_dict
from .logic.schedule import is_numeric, value_on
from .store import TrackSinceStore

_LOGGER = logging.getLogger(__name__)

type TrackSinceConfigEntry = ConfigEntry[TrackSinceRuntime]


class TrackSinceRuntime:
    """Habits of one person: definitions, history, listeners and persistence."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.store = TrackSinceStore(hass, entry.entry_id)
        self._habits: dict[str, Habit] = {}
        # Stored history per subentry id, exactly as written to the Store.
        self._history: dict[str, dict[str, Any]] = {}
        self._listeners: list[Callable[[], None]] = []
        self._unsub_midnight: Callable[[], None] | None = None
        self._dirty = False
        # Milestones awarded since the runtime started (newest last).
        self.recent_awards: list[Award] = []
        # Awards found while loading: their events are fired in ``async_start``, once the
        # listeners (the notifier) are ready. They are persisted, so they never fire again.
        self._started = False
        self._pending_awards: list[Award] = []

    # ---------- Settings of the person ----------

    @property
    def name(self) -> str:
        return str(self.entry.data.get(CONF_NAME, self.entry.title))

    @property
    def person_entity_id(self) -> str | None:
        return self.entry.options.get(CONF_PERSON) or None

    @property
    def notify_device_ids(self) -> list[str]:
        return list(self.entry.options.get(CONF_NOTIFY_DEVICES, []))

    # ---------- Time (always Home Assistant's local time zone) ----------

    def now(self) -> datetime:
        return dt_util.now()

    def today(self) -> date:
        return dt_util.now().date()

    # ---------- Loading and shutting down ----------

    async def async_load(self) -> None:
        """Load stored history, build the habits, drop history of removed habits."""
        stored = await self.store.async_load() or {}
        history: dict[str, dict[str, Any]] = dict(stored.get("habits", {}))

        habit_ids = {
            subentry_id
            for subentry_id, subentry in self.entry.subentries.items()
            if subentry.subentry_type == SUBENTRY_HABIT
        }
        removed = set(history) - habit_ids
        for subentry_id in removed:
            del history[subentry_id]
        self._history = history
        self._dirty = bool(removed)

        habits: dict[str, Habit] = {}
        for subentry_id, subentry in self.entry.subentries.items():
            if subentry.subentry_type != SUBENTRY_HABIT:
                continue
            habits[subentry_id] = habit_from_dicts(
                subentry_id, dict(subentry.data), history.get(subentry_id)
            )
        self._habits = habits

        # Clean runs pass milestone levels simply by time passing.
        self._award_all()
        if self._dirty:
            self._schedule_save()

    @callback
    def async_start(self) -> None:
        """Start the midnight refresh and announce the milestones found while loading."""
        self._started = True
        pending, self._pending_awards = self._pending_awards, []
        self._async_fire_milestones(pending)
        self._unsub_midnight = async_track_time_change(
            self.hass,
            self._async_midnight,
            hour=0,
            minute=0,
            second=MIDNIGHT_REFRESH_SECOND,
        )

    async def async_shutdown(self) -> None:
        """Stop the midnight refresh and write pending changes to disk."""
        if self._unsub_midnight is not None:
            self._unsub_midnight()
            self._unsub_midnight = None
        if self._dirty:
            await self.store.async_save(self._data_to_save())
            self._dirty = False

    # ---------- Reading ----------

    @property
    def habits(self) -> dict[str, Habit]:
        """Habits by subentry id, in subentry order (archived habits included)."""
        return self._habits

    # ---------- Listeners ----------

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener`` after every change and at midnight. Returns an unsubscribe."""
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return remove

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    # ---------- Writing ----------

    @callback
    def async_update_habit(
        self,
        subentry_id: str,
        mutate: Callable[[Habit], Habit],
        *,
        action: str | None = None,
        day: date | None = None,
    ) -> Habit:
        """Apply a pure ``logic`` mutation to a habit, award milestones, save and notify.

        Example: ``runtime.async_update_habit(sid, lambda h: toggle_day(h, today, now))``.

        Pass ``action`` (one of the ``ACTION_*`` constants) and ``day`` (default today) when the
        mutation logs or removes a day: if that day's entry really changed, a
        ``tracksince_logged`` event is fired. Every route (buttons, to-do list, actions) does so.
        """
        habit = self._habits.get(subentry_id)
        if habit is None:
            raise HomeAssistantError(f"Unknown habit: {subentry_id}")

        updated = award_milestones(mutate(habit), self.today())
        if updated is habit:
            return habit

        self._store_habit(updated)
        self._async_handle_awards(new_awards([habit], [updated]))
        self._schedule_save()
        self._notify()
        if action is not None:
            logged_day = day or self.today()
            if habit.entries.get(logged_day) != updated.entries.get(logged_day):
                self._async_fire_logged(updated, action, logged_day)
        return updated

    @callback
    def _async_fire_logged(self, habit: Habit, action: str, day: date) -> None:
        """Fire ``tracksince_logged`` for a change to one day of a habit."""
        data: dict[str, Any] = {
            "entry_id": self.entry.entry_id,
            "person": self.name,
            "habit_id": habit.id,
            "habit_name": habit.name,
            "kind": habit.kind,
            "action": action,
            "day": day.isoformat(),
        }
        if action in (ACTION_DONE, ACTION_VALUE) and is_numeric(habit):
            data["value"] = value_on(habit, day)
        self.hass.bus.async_fire(EVENT_LOGGED, data)

    def _store_habit(self, habit: Habit) -> None:
        self._habits[habit.id] = habit
        self._history[habit.id] = history_to_dict(habit)

    def _award_all(self) -> list[Award]:
        """Award milestones for every habit as of today. Returns the new awards."""
        today = self.today()
        before = list(self._habits.values())
        changed = False
        for habit in before:
            updated = award_milestones(habit, today)
            if updated is not habit:
                self._store_habit(updated)
                changed = True
        if not changed:
            return []
        awards = new_awards(before, self._habits.values())
        self._dirty = True
        self._async_handle_awards(awards)
        return awards

    @callback
    def _async_handle_awards(self, awards: list[Award]) -> None:
        """New milestones: remember them and fire ``tracksince_milestone`` for each."""
        if not awards:
            return
        self.recent_awards.extend(awards)
        _LOGGER.debug("New milestones for %s: %s", self.name, awards)
        if self._started:
            self._async_fire_milestones(awards)
        else:
            self._pending_awards.extend(awards)

    @callback
    def _async_fire_milestones(self, awards: list[Award]) -> None:
        for award in awards:
            habit = self._habits.get(award.habit_id)
            if habit is None or award.level not in habit.milestones:
                continue
            self.hass.bus.async_fire(
                EVENT_MILESTONE,
                {
                    "entry_id": self.entry.entry_id,
                    "person": self.name,
                    "habit_id": habit.id,
                    "habit_name": habit.name,
                    "kind": habit.kind,
                    "level": award.level,
                    "label": milestone_label(award.level, "en"),
                    "day": habit.milestones[award.level].isoformat(),
                    "bonus": level_bonus(habit.points, award.level),
                },
            )

    # ---------- Midnight ----------

    @callback
    def _async_midnight(self, _now: datetime) -> None:
        """A new day has started: statuses change and clean runs may reach a milestone."""
        if self._award_all():
            self._schedule_save()
        self._notify()

    # ---------- Persistence ----------

    def _data_to_save(self) -> dict[str, Any]:
        return {"habits": self._history}

    def _schedule_save(self) -> None:
        self._dirty = True
        self.store.async_delay_save(self._data_to_save, SAVE_DELAY_SECONDS)
