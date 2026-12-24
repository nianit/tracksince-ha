"""Milestones: the event, the bonus in the scores, the celebration and the badge sensors."""

from datetime import date, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_capture_events,
    async_mock_service,
)

from custom_components.tracksince.const import EVENT_MILESTONE
from custom_components.tracksince.logic.models import Entry, Habit, IntervalSchedule
from custom_components.tracksince.logic.schedule import toggle_day

MILESTONE_TAG = "tracksince_milestone_"


def _streaker(today: date, **over) -> Habit:
    """A good habit done on each of the last 6 days (streak 6), levels 1 and 3 already earned."""
    fields = {
        "id": "good_id",
        "kind": "good",
        "name": "Stretch",
        "start": today - timedelta(days=10),
        "points": 10,
        "entries": {today - timedelta(days=n): Entry() for n in range(1, 7)},
        "milestones": {1: today - timedelta(days=5), 3: today - timedelta(days=3)},
    }
    return Habit(**{**fields, **over})


def _clean(today: date, days: int, **over) -> Habit:
    fields = {
        "id": "bad_id",
        "kind": "bad",
        "name": "Sugar",
        "start": today - timedelta(days=days),
        "points": 10,
    }
    return Habit(**{**fields, **over})


def _phone(hass: HomeAssistant) -> tuple[str, list]:
    mobile = MockConfigEntry(domain="mobile_app", title="Pixel", data={"device_name": "Pixel"})
    mobile.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=mobile.entry_id, identifiers={("mobile_app", "pixel")}, name="Pixel"
    )
    return device.id, async_mock_service(hass, "notify", "mobile_app_pixel")


def _celebrations(calls: list) -> list:
    """The milestone notifications among the calls (logging also clears the reminder)."""
    return [c for c in calls if c.data.get("data", {}).get("tag", "").startswith(MILESTONE_TAG)]


async def _log_today(hass: HomeAssistant, entry: MockConfigEntry, habit_id: str) -> None:
    runtime = entry.runtime_data
    now = runtime.now()
    runtime.async_update_habit(
        habit_id, lambda h: toggle_day(h, runtime.today(), now), action="done"
    )
    await hass.async_block_till_done()


async def test_event_fires_once_when_a_log_reaches_a_level(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    today = dt_util.now().date()
    events = async_capture_events(hass, EVENT_MILESTONE)
    entry = await setup_entry(make_entry([_streaker(today)]))
    assert events == []  # stored levels 1 and 3 are not new

    await _log_today(hass, entry, "good_id")

    assert [event.data for event in events] == [
        {
            "entry_id": entry.entry_id,
            "person": "Niclas",
            "habit_id": "good_id",
            "habit_name": "Stretch",
            "kind": "good",
            "level": 7,
            "label": "1 week",
            "day": today.isoformat(),
            "bonus": 35,
        }
    ]


async def test_no_event_for_an_edit_that_reaches_no_new_level(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    today = dt_util.now().date()
    events = async_capture_events(hass, EVENT_MILESTONE)
    entry = await setup_entry(make_entry([_streaker(today)]))
    await _log_today(hass, entry, "good_id")
    assert len(events) == 1

    await _log_today(hass, entry, "good_id")  # toggles today off again
    await _log_today(hass, entry, "good_id")  # and on: level 7 is already earned
    assert len(events) == 1


async def test_no_event_again_after_a_reload(hass: HomeAssistant, make_entry, setup_entry) -> None:
    today = dt_util.now().date()
    events = async_capture_events(hass, EVENT_MILESTONE)
    entry = await setup_entry(make_entry([_streaker(today)]))
    await _log_today(hass, entry, "good_id")
    assert len(events) == 1

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert len(events) == 1
    assert 7 in entry.runtime_data.habits["good_id"].milestones


async def test_levels_found_while_loading_fire_once_and_not_after_a_restart(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    today = dt_util.now().date()
    events = async_capture_events(hass, EVENT_MILESTONE)
    entry = await setup_entry(make_entry([_clean(today, 8)]))

    assert [(e.data["habit_id"], e.data["level"], e.data["kind"]) for e in events] == [
        ("bad_id", 1, "bad"),
        ("bad_id", 3, "bad"),
        ("bad_id", 7, "bad"),
    ]
    assert [e.data["bonus"] for e in events] == [5, 15, 35]

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(events) == 3  # persisted on unload, so not awarded again


async def test_bonus_is_part_of_the_scores(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_streaker(today)]))
    # 6 days x 10 + bonus of levels 1 and 3 (5 + 15)
    assert hass.states.get(entity_id("sensor", "good_id_points")).state == "80"

    await _log_today(hass, entry, "good_id")

    # 7 days x 10 + bonus of levels 1, 3 and 7 (5 + 15 + 35)
    assert hass.states.get(entity_id("sensor", "good_id_points")).state == "125"
    assert hass.states.get(entity_id("sensor", f"{entry.entry_id}_total_score")).state == "125"
    assert hass.states.get(entity_id("sensor", f"{entry.entry_id}_level")).state == "2"


async def test_celebration_notification_is_sent(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    today = dt_util.now().date()
    device_id, calls = _phone(hass)
    entry = await setup_entry(
        make_entry([_streaker(today)], options={"notify_devices": [device_id]})
    )
    assert calls == []

    await _log_today(hass, entry, "good_id")

    calls = _celebrations(calls)
    assert len(calls) == 1
    assert calls[0].data["message"] == "🍀 Stretch: 1 week streak! +35 points"
    assert calls[0].data["data"] == {
        "tag": "tracksince_milestone_good_id",
        "group": "tracksince",
        "channel": "TrackSince",
    }  # no action buttons


async def test_celebration_can_be_turned_off(hass: HomeAssistant, make_entry, setup_entry) -> None:
    today = dt_util.now().date()
    device_id, calls = _phone(hass)
    entry = await setup_entry(
        make_entry(
            [_streaker(today)],
            options={"notify_devices": [device_id], "celebrate_milestones": False},
        )
    )
    await _log_today(hass, entry, "good_id")
    assert _celebrations(calls) == []


async def test_celebration_is_off_when_notifications_are_off(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    today = dt_util.now().date()
    device_id, calls = _phone(hass)
    entry = await setup_entry(
        make_entry(
            [_streaker(today)],
            options={"notify_devices": [device_id], "notifications_enabled": False},
        )
    )
    await _log_today(hass, entry, "good_id")
    assert _celebrations(calls) == []


async def test_many_levels_at_once_give_one_notification(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    today = dt_util.now().date()
    events = async_capture_events(hass, EVENT_MILESTONE)
    device_id, calls = _phone(hass)
    await setup_entry(make_entry([_clean(today, 400)], options={"notify_devices": [device_id]}))

    assert len(events) == 9
    assert [c.data["message"] for c in _celebrations(calls)] == [
        "👑 Sugar: 1 year clean! +1825 points"
    ]


@pytest.mark.parametrize(("language", "unit"), [("en", "times"), ("sv", "gånger")])
async def test_next_milestone_of_a_weekly_habit_counts_times(
    hass: HomeAssistant, make_entry, setup_entry, entity_id, language: str, unit: str
) -> None:
    today = dt_util.now().date()
    hass.config.language = language
    await setup_entry(make_entry([_streaker(today, schedule=IntervalSchedule(7))]))

    state_id = entity_id("sensor", "good_id_next_milestone")
    assert hass.states.get(state_id).attributes["unit_of_measurement"] == unit


async def test_next_milestone_and_badges_sensors(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_streaker(today), _clean(today, 400)]))

    next_good = hass.states.get(entity_id("sensor", "good_id_next_milestone"))
    assert next_good.state == "1"  # streak 6, next level 7
    assert next_good.attributes["unit_of_measurement"] == "d"
    assert hass.states.get(entity_id("sensor", "good_id_badges")).state == "2"

    # 400 days clean: every level is earned and there is no next one.
    assert hass.states.get(entity_id("sensor", "bad_id_next_milestone")).state == "unknown"
    assert hass.states.get(entity_id("sensor", "bad_id_badges")).state == "9"

    await _log_today(hass, entry, "good_id")
    assert hass.states.get(entity_id("sensor", "good_id_badges")).state == "3"
    assert hass.states.get(entity_id("sensor", "good_id_next_milestone")).state == "7"  # 14 - 7
