"""Setup tests for the TrackSince integration."""

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.tracksince.const import DOMAIN


async def test_setup_entry(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Test", data={"name": "Test"})
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
