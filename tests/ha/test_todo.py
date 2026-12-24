"""The person's Today list."""

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_capture_events

from custom_components.tracksince.const import EVENT_LOGGED
from custom_components.tracksince.logic.models import (
    Entry,
    Habit,
    IntervalSchedule,
    WeekdaysSchedule,
)
from custom_components.tracksince.logic.schedule import is_done, is_skip, value_on


def _habits(today) -> list[Habit]:
    start = today - timedelta(days=10)
    return [
        # Done two days ago, every day: due today.
        Habit(
            id="due_id",
            kind="good",
            name="Stretch",
            start=start,
            entries={today - timedelta(days=2): Entry()},
        ),
        Habit(id="water_id", kind="good", name="Water", start=start, target=8, unit="glasses"),
        # Done today: stays on the list, completed.
        Habit(id="done_id", kind="good", name="Read", start=start, entries={today: Entry()}),
        # Every second day, done yesterday: not on today's list.
        Habit(
            id="ok_id",
            kind="good",
            name="Run",
            start=start,
            schedule=IntervalSchedule(2),
            entries={today - timedelta(days=1): Entry()},
        ),
        # Bad and archived habits never appear.
        Habit(id="bad_id", kind="bad", name="Sugar", start=start),
        Habit(id="old_id", kind="good", name="Old", start=start, archived=True),
    ]


async def _items(hass: HomeAssistant, entity_id: str) -> dict[str, dict]:
    result = await hass.services.async_call(
        "todo", "get_items", {"entity_id": entity_id}, blocking=True, return_response=True
    )
    return {item["uid"]: item for item in result[entity_id]["items"]}


async def test_list_shows_the_habits_that_are_on_today(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry(_habits(today)))
    todo = entity_id("todo", f"{entry.entry_id}_today")

    items = await _items(hass, todo)

    assert set(items) == {"due_id", "water_id", "done_id"}
    assert items["due_id"]["status"] == "needs_action"
    assert items["done_id"]["status"] == "completed"
    assert items["water_id"]["summary"] == "Water (0/8 glasses)"
    # The state is the number of unchecked items.
    assert hass.states.get(todo).state == "2"


async def test_checking_an_item_logs_the_habit(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry(_habits(today)))
    todo = entity_id("todo", f"{entry.entry_id}_today")

    await hass.services.async_call(
        "todo",
        "update_item",
        {"entity_id": todo, "item": "due_id", "status": "completed"},
        blocking=True,
    )
    await hass.services.async_call(
        "todo",
        "update_item",
        {"entity_id": todo, "item": "water_id", "status": "completed"},
        blocking=True,
    )
    await hass.async_block_till_done()

    habits = entry.runtime_data.habits
    assert is_done(habits["due_id"], today)
    assert value_on(habits["water_id"], today) == 8  # numeric habits get their full target
    items = await _items(hass, todo)
    assert items["due_id"]["status"] == "completed"
    assert items["water_id"]["summary"] == "Water (8/8 glasses)"
    assert hass.states.get(todo).state == "0"
    # The habit's sensors follow.
    assert hass.states.get(entity_id("sensor", "due_id_status")).state == "ok"


async def test_unchecking_an_item_removes_todays_entry(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry(_habits(today)))
    todo = entity_id("todo", f"{entry.entry_id}_today")

    await hass.services.async_call(
        "todo",
        "update_item",
        {"entity_id": todo, "item": "done_id", "status": "needs_action"},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert today not in entry.runtime_data.habits["done_id"].entries
    assert (await _items(hass, todo))["done_id"]["status"] == "needs_action"


@pytest.mark.parametrize("before", [3, 0])
async def test_unchecking_puts_back_the_partial_amount(
    hass: HomeAssistant, make_entry, setup_entry, entity_id, before: int
) -> None:
    today = dt_util.now().date()
    habit = Habit(
        id="water_id",
        kind="good",
        name="Water",
        start=today,
        target=8,
        entries={today: Entry(value=before)} if before else {},
    )
    entry = await setup_entry(make_entry([habit]))
    todo = entity_id("todo", f"{entry.entry_id}_today")
    events = async_capture_events(hass, EVENT_LOGGED)

    for status in ("completed", "needs_action"):
        await hass.services.async_call(
            "todo",
            "update_item",
            {"entity_id": todo, "item": "water_id", "status": status},
            blocking=True,
        )
    await hass.async_block_till_done()

    habit = entry.runtime_data.habits["water_id"]
    assert value_on(habit, today) == before
    assert (today in habit.entries) is bool(before)
    assert [event.data["action"] for event in events] == ["done", "undo"]


async def test_a_rest_day_counts_as_handled(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    habit = Habit(
        id="rest_id",
        kind="good",
        name="Swim",
        start=today - timedelta(days=5),
        entries={today: Entry(skip=True)},
    )
    entry = await setup_entry(make_entry([habit]))
    todo = entity_id("todo", f"{entry.entry_id}_today")

    assert is_skip(entry.runtime_data.habits["rest_id"], today)
    assert (await _items(hass, todo))["rest_id"]["status"] == "completed"


async def test_weekday_habit_on_another_weekday_is_not_listed(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    other_day = (today.weekday() + 3) % 7
    habit = Habit(
        id="wd_id",
        kind="good",
        name="Gym",
        start=today - timedelta(days=1),
        schedule=WeekdaysSchedule(days=(other_day,)),
    )
    entry = await setup_entry(make_entry([habit]))

    assert await _items(hass, entity_id("todo", f"{entry.entry_id}_today")) == {}


async def test_items_cannot_be_added_or_removed(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry(_habits(today)))
    todo = entity_id("todo", f"{entry.entry_id}_today")

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "todo", "add_item", {"entity_id": todo, "item": "New"}, blocking=True
        )
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "todo", "remove_item", {"entity_id": todo, "item": ["due_id"]}, blocking=True
        )
