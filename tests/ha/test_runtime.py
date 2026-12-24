"""Runtime: loading habits, saving history, listeners, milestones and the midnight refresh."""

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_capture_events, async_fire_time_changed

from custom_components.tracksince.const import DOMAIN, EVENT_MILESTONE
from custom_components.tracksince.logic.models import Habit
from custom_components.tracksince.logic.schedule import toggle_day


def _good(today, habit_id="good_id", name="Stretch") -> Habit:
    return Habit(id=habit_id, kind="good", name=name, start=today - timedelta(days=3))


def _bad(today, days_clean, habit_id="bad_id", name="Sugar") -> Habit:
    return Habit(id=habit_id, kind="bad", name=name, start=today - timedelta(days=days_clean))


async def test_runtime_builds_habits_from_subentries_and_store(
    hass: HomeAssistant, make_entry, setup_entry, hass_storage
) -> None:
    today = dt_util.now().date()
    yesterday = today - timedelta(days=1)
    entry = make_entry([_good(today), _bad(today, 2)])
    key = f"{DOMAIN}.{entry.entry_id}"
    hass_storage[key] = {
        "version": 1,
        "minor_version": 1,
        "key": key,
        "data": {"habits": {"good_id": {"entries": {yesterday.isoformat(): {"value": 5}}}}},
    }
    await setup_entry(entry)

    habits = entry.runtime_data.habits
    assert list(habits) == ["good_id", "bad_id"]
    assert habits["good_id"].entries[yesterday].value == 5
    assert habits["bad_id"].entries == {}


async def test_update_is_saved_and_survives_reload(
    hass: HomeAssistant, make_entry, setup_entry, hass_storage
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_good(today)]))
    runtime = entry.runtime_data

    now = runtime.now()
    updated = runtime.async_update_habit("good_id", lambda habit: toggle_day(habit, today, now))
    assert today in updated.entries
    assert runtime.habits["good_id"] is updated

    # Reloading unloads first, which writes the pending change to the Store.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    key = f"{DOMAIN}.{entry.entry_id}"
    assert today.isoformat() in hass_storage[key]["data"]["habits"]["good_id"]["entries"]
    assert hass_storage[key]["version"] == 1
    assert today in entry.runtime_data.habits["good_id"].entries


async def test_update_unknown_habit_raises(make_entry, setup_entry) -> None:
    entry = await setup_entry(make_entry())

    with pytest.raises(HomeAssistantError):
        entry.runtime_data.async_update_habit("missing", lambda habit: habit)


async def test_listeners_are_notified_until_removed(make_entry, setup_entry) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_good(today)]))
    runtime = entry.runtime_data
    calls: list[int] = []

    remove = runtime.async_add_listener(lambda: calls.append(1))
    runtime.async_update_habit("good_id", lambda h: toggle_day(h, today, runtime.now()))
    assert calls == [1]

    remove()
    runtime.async_update_habit("good_id", lambda h: toggle_day(h, today, runtime.now()))
    assert calls == [1]


async def test_midnight_refresh_notifies_listeners(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_good(today)]))
    calls: list[int] = []
    entry.runtime_data.async_add_listener(lambda: calls.append(1))

    next_midnight = dt_util.start_of_local_day(today + timedelta(days=1))
    async_fire_time_changed(hass, next_midnight + timedelta(seconds=6))
    await hass.async_block_till_done()

    assert len(calls) >= 1


async def test_clean_run_milestones_are_awarded_and_stored(
    hass: HomeAssistant, make_entry, setup_entry, hass_storage
) -> None:
    today = dt_util.now().date()
    events = async_capture_events(hass, EVENT_MILESTONE)
    entry = await setup_entry(make_entry([_bad(today, 8)]))
    runtime = entry.runtime_data

    # 8 days clean: the 1, 3 and 7 day levels are earned, dated today.
    assert runtime.habits["bad_id"].milestones == {1: today, 3: today, 7: today}
    assert [(event.data["habit_id"], event.data["level"]) for event in events] == [
        ("bad_id", 1),
        ("bad_id", 3),
        ("bad_id", 7),
    ]

    assert await hass.config_entries.async_unload(entry.entry_id)
    key = f"{DOMAIN}.{entry.entry_id}"
    assert hass_storage[key]["data"]["habits"]["bad_id"]["milestones"] == {
        "1": today.isoformat(),
        "3": today.isoformat(),
        "7": today.isoformat(),
    }


async def test_history_of_removed_habits_is_dropped(
    hass: HomeAssistant, make_entry, setup_entry, hass_storage
) -> None:
    today = dt_util.now().date()
    entry = make_entry([_good(today)])
    key = f"{DOMAIN}.{entry.entry_id}"
    hass_storage[key] = {
        "version": 1,
        "minor_version": 1,
        "key": key,
        "data": {
            "habits": {
                "good_id": {"entries": {today.isoformat(): {}}, "milestones": {}},
                "removed_id": {"entries": {today.isoformat(): {}}, "milestones": {}},
            }
        },
    }
    await setup_entry(entry)

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert list(hass_storage[key]["data"]["habits"]) == ["good_id"]


async def test_removing_the_entry_deletes_its_history(
    hass: HomeAssistant, make_entry, setup_entry, hass_storage
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_good(today)]))
    entry.runtime_data.async_update_habit("good_id", lambda h: toggle_day(h, today, dt_util.now()))
    key = f"{DOMAIN}.{entry.entry_id}"

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()

    assert key not in hass_storage
