"""Base classes for TrackSince entities.

Every entity reads its state from the runtime and subscribes to its listeners, so a button press,
a to-do check, a reload of the day at midnight or any other change refreshes it.

* :class:`TrackSinceHabitEntity` - one device per habit (a config subentry).
* :class:`TrackSincePersonEntity` - one device per person (the config entry).

The habit device is not linked to the person device with ``via_device``: that parameter is
deprecated in Home Assistant 2026.12 and needs the device registry id of the person device. Habit
devices are grouped under the person through their config entry instead.
"""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .logic.format import Lang

if TYPE_CHECKING:
    from .logic.models import Habit
    from .runtime import TrackSinceRuntime


def language_of(hass: HomeAssistant) -> Lang:
    """Language for texts produced by the logic: Swedish or (default) English."""
    return "sv" if hass.config.language.lower().startswith("sv") else "en"


class TrackSinceEntity(Entity):
    """Common behaviour: named through translations, never polled, refreshed by the runtime."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: TrackSinceRuntime, owner_id: str, key: str) -> None:
        """``owner_id`` is the subentry id (habit) or the entry id (person)."""
        self.runtime = runtime
        self._attr_translation_key = key
        self._attr_unique_id = f"{owner_id}_{key}"

    async def async_added_to_hass(self) -> None:
        """Refresh whenever the runtime changes (a log, an undo, the midnight refresh)."""
        await super().async_added_to_hass()
        self.async_on_remove(self.runtime.async_add_listener(self._handle_runtime_update))

    @callback
    def _handle_runtime_update(self) -> None:
        self.async_write_ha_state()

    @property
    def today(self) -> date:
        return self.runtime.today()


class TrackSinceHabitEntity(TrackSinceEntity):
    """An entity of one habit; all entities of a habit share one device."""

    def __init__(self, runtime: TrackSinceRuntime, subentry_id: str, key: str) -> None:
        super().__init__(runtime, subentry_id, key)
        self.subentry_id = subentry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, subentry_id)},
            name=runtime.habits[subentry_id].name,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def habit(self) -> Habit:
        return self.runtime.habits[self.subentry_id]


class TrackSincePersonEntity(TrackSinceEntity):
    """An entity of the person (score, level, to-do list, calendar)."""

    def __init__(self, runtime: TrackSinceRuntime, key: str) -> None:
        super().__init__(runtime, runtime.entry.entry_id, key)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, runtime.entry.entry_id)},
            name=runtime.name,
            entry_type=DeviceEntryType.SERVICE,
        )
