"""HA tests need Home Assistant (Python 3.14, Linux); skip them elsewhere."""

from collections.abc import AsyncGenerator, Callable
from typing import Any

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant")

from homeassistant.config_entries import ConfigEntryState  # noqa: E402
from homeassistant.core import HomeAssistant  # noqa: E402
from homeassistant.helpers import entity_registry as er  # noqa: E402
from homeassistant.util import slugify  # noqa: E402
from pytest_homeassistant.common import MockConfigEntry  # noqa: E402

from custom_components.tracksince.const import (  # noqa: E402
    DOMAIN,
    STORAGE_MINOR_VERSION,
    STORAGE_VERSION,
    SUBENTRY_HABIT,
)
from custom_components.tracksince.logic.models import (  # noqa: E402
    Habit,
    definition_to_dict,
    history_to_dict,
)

ENTRY_ID = "niclas_entry"


@pytest.fixture(autouse=True)
async def unload_entries(hass: HomeAssistant) -> AsyncGenerator[None]:
    """Unload every loaded TrackSince entry at the end of a test.

    This flushes pending Store writes and cancels the midnight timer, so no timers linger.
    """
    yield
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


@pytest.fixture
def make_entry(hass: HomeAssistant, hass_storage: dict[str, Any]) -> Callable[..., MockConfigEntry]:
    """Create a person entry (added to hass, not set up).

    ``habits`` are logic ``Habit`` objects whose ``id`` becomes the subentry id. The definitions
    go into the subentries; the history (``entries`` and ``milestones``) is seeded into the
    Store, because that is where the integration keeps it.
    """

    def _make(habits: list[Habit] | None = None, **kwargs: Any) -> MockConfigEntry:
        subentries = [
            {
                "subentry_id": habit.id,
                "subentry_type": SUBENTRY_HABIT,
                "title": habit.name,
                "unique_id": slugify(habit.name),
                "data": definition_to_dict(habit),
            }
            for habit in habits or []
        ]
        entry_id = kwargs.pop("entry_id", ENTRY_ID)
        if habits:
            key = f"{DOMAIN}.{entry_id}"
            hass_storage[key] = {
                "version": STORAGE_VERSION,
                "minor_version": STORAGE_MINOR_VERSION,
                "key": key,
                "data": {"habits": {habit.id: history_to_dict(habit) for habit in habits}},
            }
        entry = MockConfigEntry(
            entry_id=entry_id,
            domain=DOMAIN,
            title="Niclas",
            data={"name": "Niclas"},
            unique_id="niclas",
            subentries_data=subentries,
            **kwargs,
        )
        entry.add_to_hass(hass)
        return entry

    return _make


@pytest.fixture
def setup_entry(hass: HomeAssistant) -> Callable[[MockConfigEntry], Any]:
    """Set up an entry and wait until everything has settled."""

    async def _setup(entry: MockConfigEntry) -> MockConfigEntry:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert entry.state is ConfigEntryState.LOADED
        return entry

    return _setup


@pytest.fixture
def entity_id(hass: HomeAssistant) -> Callable[[str, str], str]:
    """Look up an entity id by platform and unique id (``<subentry or entry id>_<key>``)."""

    def _lookup(platform: str, unique_id: str) -> str:
        found = er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)
        assert found is not None, f"no {platform} entity with unique id {unique_id}"
        return found

    return _lookup
