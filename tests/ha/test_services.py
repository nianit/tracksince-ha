"""The tracksince.* actions and the tracksince_logged event."""

from datetime import date, timedelta
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_capture_events

from custom_components.tracksince.const import DOMAIN, EVENT_LOGGED
from custom_components.tracksince.logic.models import Entry, Habit
from custom_components.tracksince.logic.schedule import is_done, is_skip, is_slip, value_on


def _habits(today: date) -> list[Habit]:
    start = today - timedelta(days=5)
    return [
        Habit(
            id="good_id",
            kind="good",
            name="Stretch",
            start=start,
            entries={today - timedelta(days=2): Entry()},
        ),
        Habit(id="water_id", kind="good", name="Water", start=start, target=3, unit="glasses"),
        Habit(id="bad_id", kind="bad", name="Sugar", start=start),
    ]


@pytest.fixture
def today() -> date:
    return dt_util.now().date()


@pytest.fixture
async def entry(hass: HomeAssistant, make_entry, setup_entry, today):
    return await setup_entry(make_entry(_habits(today)))


@pytest.fixture
def device_id(hass: HomeAssistant, entry):
    def _lookup(owner_id: str) -> str:
        device = dr.async_get(hass).async_get_device_by_identifier(
            (DOMAIN, owner_id), entry.entry_id
        )
        assert device is not None
        return device.id

    return _lookup


async def _call(
    hass: HomeAssistant, service: str, data: dict[str, Any], *, response: bool = False
) -> Any:
    result = await hass.services.async_call(
        DOMAIN, service, data, blocking=True, return_response=response
    )
    await hass.async_block_till_done()
    return result


def _event_data(entry, habit: Habit, action: str, day: date, **extra: Any) -> dict[str, Any]:
    return {
        "entry_id": entry.entry_id,
        "person": "Niclas",
        "habit_id": habit.id,
        "habit_name": habit.name,
        "kind": habit.kind,
        "action": action,
        "day": day.isoformat(),
        **extra,
    }


# ---------- Actions ----------


async def test_log_by_device_marks_today_done_and_fires_the_event(
    hass: HomeAssistant, entry, device_id, today, entity_id
) -> None:
    events = async_capture_events(hass, EVENT_LOGGED)
    habit = entry.runtime_data.habits["good_id"]

    await _call(hass, "log", {"device_id": device_id("good_id")})

    assert is_done(entry.runtime_data.habits["good_id"], today)
    assert hass.states.get(entity_id("sensor", "good_id_status")).state == "ok"
    assert [event.data for event in events] == [_event_data(entry, habit, "done", today)]


async def test_log_by_entity_and_a_past_day(hass: HomeAssistant, entry, today, entity_id) -> None:
    events = async_capture_events(hass, EVENT_LOGGED)
    yesterday = today - timedelta(days=1)

    await _call(
        hass,
        "log",
        {"entity_id": entity_id("button", "good_id_done"), "day": yesterday.isoformat()},
    )

    habit = entry.runtime_data.habits["good_id"]
    assert is_done(habit, yesterday)
    assert not is_done(habit, today)
    assert events[0].data["day"] == yesterday.isoformat()


async def test_log_accepts_any_entity_of_the_habit(
    hass: HomeAssistant, entry, today, entity_id
) -> None:
    await _call(hass, "log", {"entity_id": entity_id("sensor", "good_id_days_since")})
    assert is_done(entry.runtime_data.habits["good_id"], today)


async def test_log_a_numeric_habit_gets_its_target_or_a_given_value(
    hass: HomeAssistant, entry, device_id, today
) -> None:
    events = async_capture_events(hass, EVENT_LOGGED)
    water = device_id("water_id")

    await _call(hass, "log", {"device_id": water})
    assert value_on(entry.runtime_data.habits["water_id"], today) == 3

    await _call(hass, "log", {"device_id": water, "value": 2})
    assert value_on(entry.runtime_data.habits["water_id"], today) == 2

    habit = entry.runtime_data.habits["water_id"]
    assert [event.data for event in events] == [
        _event_data(entry, habit, "done", today, value=3),
        _event_data(entry, habit, "value", today, value=2),
    ]


async def test_log_with_value_needs_a_numeric_habit(hass: HomeAssistant, entry, device_id) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, "log", {"device_id": device_id("good_id"), "value": 2})
    assert err.value.translation_key == "not_numeric"


async def test_log_on_a_bad_habit_is_refused(hass: HomeAssistant, entry, device_id) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, "log", {"device_id": device_id("bad_id")})
    assert err.value.translation_key == "good_habits_only"


async def test_rest(hass: HomeAssistant, entry, device_id, today) -> None:
    events = async_capture_events(hass, EVENT_LOGGED)

    await _call(hass, "rest", {"device_id": device_id("good_id")})

    habit = entry.runtime_data.habits["good_id"]
    assert is_skip(habit, today)
    assert [event.data for event in events] == [_event_data(entry, habit, "rest", today)]

    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, "rest", {"device_id": device_id("bad_id")})
    assert err.value.translation_key == "good_habits_only"


async def test_slip_with_trigger_and_note(hass: HomeAssistant, entry, device_id, today) -> None:
    events = async_capture_events(hass, EVENT_LOGGED)

    await _call(
        hass,
        "slip",
        {"device_id": device_id("bad_id"), "trigger": "Stress", "note": "Long day"},
    )

    habit = entry.runtime_data.habits["bad_id"]
    assert is_slip(habit, today)
    assert habit.entries[today].trigger == "Stress"
    assert habit.entries[today].note == "Long day"
    assert [event.data for event in events] == [_event_data(entry, habit, "slip", today)]


async def test_slip_rules(hass: HomeAssistant, entry, device_id, today) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, "slip", {"device_id": device_id("good_id")})
    assert err.value.translation_key == "bad_habits_only"

    before_start = (today - timedelta(days=6)).isoformat()
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, "slip", {"device_id": device_id("bad_id"), "day": before_start})
    assert err.value.translation_key == "day_before_start"


async def test_undo_removes_the_day_and_only_fires_when_something_changed(
    hass: HomeAssistant, entry, device_id, today
) -> None:
    good = device_id("good_id")
    await _call(hass, "log", {"device_id": good})
    events = async_capture_events(hass, EVENT_LOGGED)

    await _call(hass, "undo", {"device_id": good})
    assert today not in entry.runtime_data.habits["good_id"].entries
    assert [event.data["action"] for event in events] == ["undo"]

    await _call(hass, "undo", {"device_id": good})
    assert len(events) == 1


async def test_add_value(hass: HomeAssistant, entry, device_id, today) -> None:
    events = async_capture_events(hass, EVENT_LOGGED)
    water = device_id("water_id")

    await _call(hass, "add_value", {"device_id": water})
    assert value_on(entry.runtime_data.habits["water_id"], today) == 1
    await _call(hass, "add_value", {"device_id": water, "amount": 2})
    assert value_on(entry.runtime_data.habits["water_id"], today) == 3

    habit = entry.runtime_data.habits["water_id"]
    assert [event.data for event in events] == [
        _event_data(entry, habit, "value", today, value=1),
        _event_data(entry, habit, "value", today, value=3),
    ]

    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, "add_value", {"device_id": device_id("good_id")})
    assert err.value.translation_key == "not_numeric"


async def test_future_days_are_refused(hass: HomeAssistant, entry, device_id, today) -> None:
    events = async_capture_events(hass, EVENT_LOGGED)
    tomorrow = (today + timedelta(days=1)).isoformat()

    for service in ("log", "rest", "undo", "add_value"):
        with pytest.raises(ServiceValidationError) as err:
            await _call(hass, service, {"device_id": device_id("water_id"), "day": tomorrow})
        assert err.value.translation_key == "day_in_future"

    assert not events
    assert entry.runtime_data.habits["water_id"].entries == {}


# ---------- Targets ----------


async def test_several_targets_are_all_changed_or_none(
    hass: HomeAssistant, entry, device_id, today
) -> None:
    await _call(hass, "log", {"device_id": [device_id("good_id"), device_id("water_id")]})
    assert is_done(entry.runtime_data.habits["good_id"], today)
    assert is_done(entry.runtime_data.habits["water_id"], today)

    # One bad habit among the targets: nothing is changed.
    await _call(hass, "undo", {"device_id": [device_id("good_id"), device_id("water_id")]})
    with pytest.raises(ServiceValidationError):
        await _call(hass, "log", {"device_id": [device_id("good_id"), device_id("bad_id")]})
    assert not is_done(entry.runtime_data.habits["good_id"], today)


async def test_invalid_targets(hass: HomeAssistant, entry, device_id, entity_id, today) -> None:
    person_device = device_id(entry.entry_id)
    person_entity = entity_id("sensor", f"{entry.entry_id}_total_score")

    for target, key in (
        ({}, "target_required"),
        ({"device_id": person_device}, "target_not_a_habit"),
        ({"entity_id": person_entity}, "target_not_a_habit"),
        ({"entity_id": "sensor.does_not_exist"}, "target_not_a_habit"),
    ):
        with pytest.raises(ServiceValidationError) as err:
            await _call(hass, "log", target)
        assert err.value.translation_domain == DOMAIN
        assert err.value.translation_key == key

    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, "log", {"device_id": "no-such-device"})
    assert err.value.translation_key == "service_device_not_found"


# ---------- get_history ----------


async def test_get_history_returns_numbers_and_entries(
    hass: HomeAssistant, entry, device_id, today
) -> None:
    long_ago = today - timedelta(days=4)
    await _call(hass, "log", {"device_id": device_id("good_id"), "day": long_ago.isoformat()})
    await _call(hass, "log", {"device_id": device_id("good_id")})

    response = await _call(hass, "get_history", {"device_id": device_id("good_id")}, response=True)

    assert list(response) == ["good_id"]
    history = response["good_id"]
    assert history["name"] == "Stretch"
    assert history["person"] == "Niclas"
    assert history["kind"] == "good"
    assert history["days_since"] == 0
    assert history["status"] == "ok"
    assert history["current_run"] == 1
    assert history["best"] == 1
    assert history["points"] == 4  # three done days plus the bonus of the first milestone (1 day)
    assert [(item["day"], item["type"]) for item in history["entries"]] == [
        (long_ago.isoformat(), "done"),
        ((today - timedelta(days=2)).isoformat(), "done"),
        (today.isoformat(), "done"),
    ]
    assert history["entries"][-1]["at"]


async def test_get_history_range_and_several_habits(
    hass: HomeAssistant, entry, device_id, entity_id, today
) -> None:
    await _call(hass, "slip", {"device_id": device_id("bad_id"), "trigger": "Stress"})

    response = await _call(
        hass,
        "get_history",
        {
            "device_id": device_id("bad_id"),
            "entity_id": entity_id("sensor", "good_id_days_since"),
            "start": (today - timedelta(days=1)).isoformat(),
            "end": today.isoformat(),
        },
        response=True,
    )

    assert set(response) == {"bad_id", "good_id"}
    assert response["good_id"]["entries"] == []
    assert response["bad_id"]["status"] == "slipped"
    assert response["bad_id"]["entries"] == [
        {
            "day": today.isoformat(),
            "type": "slip",
            "trigger": "Stress",
            "at": response["bad_id"]["entries"][0]["at"],
        }
    ]


async def test_get_history_rejects_a_backwards_range(
    hass: HomeAssistant, entry, device_id, today
) -> None:
    with pytest.raises(ServiceValidationError) as err:
        await _call(
            hass,
            "get_history",
            {
                "device_id": device_id("good_id"),
                "start": today.isoformat(),
                "end": (today - timedelta(days=1)).isoformat(),
            },
            response=True,
        )
    assert err.value.translation_key == "invalid_range"


# ---------- Event from the other routes ----------


async def test_buttons_and_the_todo_list_fire_the_event_too(
    hass: HomeAssistant, entry, entity_id, today
) -> None:
    events = async_capture_events(hass, EVENT_LOGGED)

    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id("button", "good_id_done")}, blocking=True
    )
    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id("button", "water_id_plus_one")}, blocking=True
    )
    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id("button", "bad_id_slipped")}, blocking=True
    )
    await hass.services.async_call(
        "todo",
        "update_item",
        {
            "entity_id": entity_id("todo", f"{entry.entry_id}_today"),
            "item": "water_id",
            "status": "completed",
        },
        blocking=True,
    )
    await hass.async_block_till_done()

    assert [(event.data["habit_id"], event.data["action"]) for event in events] == [
        ("good_id", "done"),
        ("water_id", "value"),
        ("bad_id", "slip"),
        ("water_id", "done"),
    ]
    assert events[1].data["value"] == 1
    assert events[3].data["value"] == 3
