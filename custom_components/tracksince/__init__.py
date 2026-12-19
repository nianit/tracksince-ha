"""The TrackSince integration: track habits and days since events."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN, SUBENTRY_HABIT
from .notify import TrackSinceNotifier
from .runtime import TrackSinceConfigEntry, TrackSinceRuntime
from .services import async_setup_services
from .store import TrackSinceStore

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BUTTON,
    Platform.TODO,
    Platform.CALENDAR,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the TrackSince integration: register the actions once."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: TrackSinceConfigEntry) -> bool:
    """Set up a TrackSince person from a config entry."""
    runtime = TrackSinceRuntime(hass, entry)
    await runtime.async_load()
    entry.runtime_data = runtime

    _async_remove_archived_devices(hass, runtime)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # The notifier listens first, so it also sees milestones found while loading.
    notifier = TrackSinceNotifier(runtime)
    notifier.async_start()
    entry.async_on_unload(notifier.async_stop)
    runtime.async_start()

    # Adding, editing or removing a habit (subentry) or changing the options reloads the entry.
    entry.async_on_unload(entry.add_update_listener(_async_reload_on_update))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TrackSinceConfigEntry) -> bool:
    """Unload a TrackSince config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_shutdown()
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: TrackSinceConfigEntry) -> None:
    """Delete the stored history when the person is removed."""
    await TrackSinceStore(hass, entry.entry_id).async_remove()


async def _async_reload_on_update(hass: HomeAssistant, entry: TrackSinceConfigEntry) -> None:
    """Reload the entry when it, or one of its subentries, changed."""
    hass.config_entries.async_schedule_reload(entry.entry_id)


def _async_remove_archived_devices(hass: HomeAssistant, runtime: TrackSinceRuntime) -> None:
    """Archived habits have no entities: remove the device (and entities) left from before.

    Entities that a platform no longer adds would otherwise stay in the registry as unavailable.
    """
    registry = dr.async_get(hass)
    for subentry_id, subentry in runtime.entry.subentries.items():
        if subentry.subentry_type != SUBENTRY_HABIT or not runtime.habits[subentry_id].archived:
            continue
        if device := registry.async_get_device_by_identifier(
            (DOMAIN, subentry_id), runtime.entry.entry_id
        ):
            registry.async_remove_device(device.id)
