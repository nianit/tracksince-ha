"""Config flow and options flow of a TrackSince person."""

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.tracksince.config_flow import HabitSubentryFlow, TrackSinceConfigFlow
from custom_components.tracksince.const import DOMAIN


async def test_create_person(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {"name": "Niclas", "person": "person.niclas", "notify_devices": ["device_1", "device_2"]},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Niclas"
    assert result["data"] == {"name": "Niclas"}
    assert result["options"] == {
        "person": "person.niclas",
        "notify_devices": ["device_1", "device_2"],
    }

    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.unique_id == "niclas"
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.person_entity_id == "person.niclas"
    assert entry.runtime_data.notify_device_ids == ["device_1", "device_2"]
    assert entry.runtime_data.habits == {}


async def test_create_person_with_name_only(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Anna"})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {"notify_devices": []}
    await hass.async_block_till_done()
    assert result["result"].runtime_data.person_entity_id is None


async def test_blank_name_is_rejected(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "   "})

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"name": "name_required"}


async def test_duplicate_person_aborts(hass: HomeAssistant, make_entry) -> None:
    make_entry()

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "  NICLAS "}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow_changes_settings(hass: HomeAssistant, make_entry, setup_entry) -> None:
    entry = make_entry(options={"person": "person.niclas", "notify_devices": ["device_1"]})
    await setup_entry(entry)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    # Clearing the person leaves it out of the options.
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"notify_devices": ["device_2", "device_3"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        "notify_devices": ["device_2", "device_3"],
        "notifications_enabled": True,
        "celebrate_milestones": True,
    }

    # Changed options reload the entry.
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.person_entity_id is None
    assert entry.runtime_data.notify_device_ids == ["device_2", "device_3"]


async def test_habit_subentry_type_is_supported(make_entry) -> None:
    entry = make_entry()
    assert TrackSinceConfigFlow.async_get_supported_subentry_types(entry) == {
        "habit": HabitSubentryFlow
    }
