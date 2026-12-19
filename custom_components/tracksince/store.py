"""Persistent storage of habit history.

Habit *definitions* live in the config subentries. Only the history is stored here::

    {"habits": {"<subentry_id>": {"entries": {...}, "milestones": {...}}}}

The per-habit dicts are produced and read by ``logic.models.history_to_dict`` and
``logic.models.history_from_dict``.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN, STORAGE_MINOR_VERSION, STORAGE_VERSION


class TrackSinceStore(Store[dict[str, Any]]):
    """One store file per config entry: ``.storage/tracksince.<entry_id>``."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        super().__init__(
            hass,
            STORAGE_VERSION,
            f"{DOMAIN}.{entry_id}",
            minor_version=STORAGE_MINOR_VERSION,
        )

    async def _async_migrate_func(
        self,
        old_major_version: int,
        old_minor_version: int,
        old_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Migrate older storage to the current version (nothing to migrate yet)."""
        return old_data
