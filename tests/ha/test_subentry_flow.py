"""Habit subentry flow: add a good or bad habit, and edit one without losing history."""

from datetime import timedelta

from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util

from custom_components.tracksince.const import DOMAIN
from custom_components.tracksince.logic.models import Habit, IntervalSchedule


async def _start_add(hass: HomeAssistant, entry):
    return await hass.config_entries.subentries.async_init(
        (entry.entry_id, "habit"), context={"source": SOURCE_USER}
    )


def _field_names(result) -> set[str]:
    return {str(key) for key in result["data_schema"].schema}


async def _step(hass: HomeAssistant, result, user_input, expected_step_id):
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], user_input)
    assert result["type"] is FlowResultType.FORM, result
    assert result["step_id"] == expected_step_id
    return result


async def test_add_good_interval_habit(hass: HomeAssistant, make_entry, setup_entry) -> None:
    entry = await setup_entry(make_entry())
    today = dt_util.now().date()

    result = await _start_add(hass, entry)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    result = await _step(
        hass,
        result,
        {
            "kind": "good",
            "name": "Brush teeth",
            "icon": "mdi:tooth",
            "points": 2,
            "category": "Health",
        },
        "schedule",
    )
    result = await _step(hass, result, {"schedule_type": "interval"}, "interval")
    result = await _step(hass, result, {"every": 2}, "good_details")
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"reminder_1": "08:00:00", "reminder_3": "20:30:00"}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Brush teeth"
    [subentry] = entry.subentries.values()
    assert subentry.subentry_type == "habit"
    assert subentry.unique_id == "brush_teeth"
    assert subentry.data == {
        "kind": "good",
        "name": "Brush teeth",
        "icon": "mdi:tooth",
        "points": 2,
        "start": today.isoformat(),
        "schedule": {"type": "interval", "every": 2},
        "archived": False,
        "order": 0,
        "reminders": ["08:00", "20:30"],
        "category": "Health",
    }

    # Adding a habit reloads the entry, which then knows the new habit.
    await hass.async_block_till_done()
    habit = entry.runtime_data.habits[subentry.subentry_id]
    assert habit.name == "Brush teeth"
    assert habit.entries == {}


async def test_add_good_weekdays_numeric_habit(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    entry = await setup_entry(make_entry())

    result = await _start_add(hass, entry)
    result = await _step(
        hass, result, {"kind": "good", "name": "Drink water", "points": 1}, "schedule"
    )
    result = await _step(hass, result, {"schedule_type": "weekdays"}, "weekdays")

    # At least one weekday is needed.
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"days": []})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"days": "no_weekdays"}

    result = await _step(hass, result, {"days": ["4", "0", "2"]}, "good_details")

    # A unit needs a target.
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"unit": "glasses"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"unit": "unit_needs_target"}

    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"target": 8, "unit": "glasses"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY

    [subentry] = entry.subentries.values()
    assert subentry.unique_id == "drink_water"
    assert subentry.data["schedule"] == {"type": "weekdays", "days": [0, 2, 4]}
    assert subentry.data["target"] == 8
    assert subentry.data["unit"] == "glasses"
    assert subentry.data["reminders"] == []
    assert subentry.data["icon"]  # the default icon


async def test_add_per_week_habit(hass: HomeAssistant, make_entry, setup_entry) -> None:
    entry = await setup_entry(make_entry())

    result = await _start_add(hass, entry)
    result = await _step(hass, result, {"kind": "good", "name": "Run", "points": 3}, "schedule")
    result = await _step(hass, result, {"schedule_type": "per_week"}, "per_week")
    result = await _step(hass, result, {"times": 3}, "good_details")
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    [subentry] = entry.subentries.values()
    assert subentry.data["schedule"] == {"type": "per_week", "times": 3}
    assert "target" not in subentry.data


async def test_add_bad_habit(hass: HomeAssistant, make_entry, setup_entry) -> None:
    entry = await setup_entry(make_entry())
    today = dt_util.now().date()

    result = await _start_add(hass, entry)
    result = await _step(hass, result, {"kind": "bad", "name": "Sugar", "points": 1}, "bad_details")
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "clean_days": 10,
            "reason": "Sleep better",
            "cost_per_day": 25,
            "minutes_per_day": 15,
            "reminder_1": "21:00:00",
        },
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    [subentry] = entry.subentries.values()
    assert subentry.unique_id == "sugar"
    assert subentry.data["kind"] == "bad"
    assert subentry.data["start"] == (today - timedelta(days=10)).isoformat()
    assert subentry.data["reason"] == "Sleep better"
    assert subentry.data["cost_per_day"] == 25.0
    assert subentry.data["minutes_per_day"] == 15.0
    assert subentry.data["reminders"] == ["21:00"]

    await hass.async_block_till_done()
    habit = entry.runtime_data.habits[subentry.subentry_id]
    assert habit.kind == "bad"
    assert habit.start == today - timedelta(days=10)


async def test_second_habit_gets_next_order(hass: HomeAssistant, make_entry, setup_entry) -> None:
    today = dt_util.now().date()
    first = Habit(id="first", kind="good", name="Stretch", start=today)
    entry = await setup_entry(make_entry([first]))

    result = await _start_add(hass, entry)
    result = await _step(
        hass, result, {"kind": "bad", "name": "Snooze", "points": 1}, "bad_details"
    )
    await hass.config_entries.subentries.async_configure(result["flow_id"], {"clean_days": 0})

    orders = {sub.title: sub.data["order"] for sub in entry.subentries.values()}
    assert orders == {"Stretch": 0, "Snooze": 1}


async def test_duplicate_habit_name_is_rejected(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([Habit(id="h1", kind="bad", name="Sugar", start=today)]))

    result = await _start_add(hass, entry)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"kind": "bad", "name": "sugar ", "points": 1}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"name": "name_exists"}


async def test_reconfigure_keeps_history_and_start(
    hass: HomeAssistant, make_entry, setup_entry, hass_storage
) -> None:
    today = dt_util.now().date()
    yesterday = today - timedelta(days=1)
    habit = Habit(
        id="run_id",
        kind="good",
        name="Run",
        start=today - timedelta(days=5),
        points=1,
        schedule=IntervalSchedule(every=2),
        order=3,
    )
    entry = make_entry([habit])
    key = f"{DOMAIN}.{entry.entry_id}"
    hass_storage[key] = {
        "version": 1,
        "minor_version": 1,
        "key": key,
        "data": {
            "habits": {
                "run_id": {"entries": {yesterday.isoformat(): {}}, "milestones": {}},
            }
        },
    }
    await setup_entry(entry)
    assert yesterday in entry.runtime_data.habits["run_id"].entries

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "habit"),
        context={"source": SOURCE_RECONFIGURE, "subentry_id": "run_id"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    result = await _step(
        hass,
        result,
        {"name": "Run outside", "icon": "mdi:run", "points": 3},
        "schedule",
    )
    result = await _step(hass, result, {"schedule_type": "per_week"}, "per_week")
    result = await _step(hass, result, {"times": 3}, "good_details")
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"

    subentry = entry.subentries["run_id"]
    assert subentry.title == "Run outside"
    assert subentry.unique_id == "run_outside"
    assert subentry.data["start"] == (today - timedelta(days=5)).isoformat()
    assert subentry.data["order"] == 3
    assert subentry.data["points"] == 3
    assert subentry.data["archived"] is False
    assert subentry.data["schedule"] == {"type": "per_week", "times": 3}

    # The reload picks up the new definition and keeps the logged day.
    await hass.async_block_till_done()
    reloaded = entry.runtime_data.habits["run_id"]
    assert reloaded.name == "Run outside"
    assert reloaded.entries.keys() == {yesterday}


async def test_reconfigure_bad_habit_and_archive(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    today = dt_util.now().date()
    start = today - timedelta(days=20)
    entry = await setup_entry(
        make_entry([Habit(id="sugar_id", kind="bad", name="Sugar", start=start, reason="Old")])
    )

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "habit"),
        context={"source": SOURCE_RECONFIGURE, "subentry_id": "sugar_id"},
    )
    # The kind cannot change when editing.
    assert "kind" not in _field_names(result)
    # The name of the habit being edited is not "taken".
    result = await _step(
        hass,
        result,
        {"name": "Sugar", "points": 2, "archived": True},
        "bad_details",
    )
    # The start date is not asked for when editing.
    assert "clean_days" not in _field_names(result)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"reason": "New reason", "cost_per_day": 30}
    )

    assert result["type"] is FlowResultType.ABORT
    data = entry.subentries["sugar_id"].data
    assert data["start"] == start.isoformat()
    assert data["archived"] is True
    assert data["points"] == 2
    assert data["reason"] == "New reason"
    assert data["cost_per_day"] == 30.0
    assert "minutes_per_day" not in data
