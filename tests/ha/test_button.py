"""Buttons log for today; the habit sensors follow."""

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.tracksince.const import DOMAIN
from custom_components.tracksince.logic.models import Entry, Habit
from custom_components.tracksince.logic.schedule import is_done, is_skip, is_slip, value_on


async def _press(hass: HomeAssistant, entity_id: str) -> None:
    await hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)
    await hass.async_block_till_done()


def _good(today, **over) -> Habit:
    fields = {
        "id": "good_id",
        "kind": "good",
        "name": "Stretch",
        "start": today - timedelta(days=5),
        "entries": {today - timedelta(days=2): Entry()},
    }
    fields.update(over)
    return Habit(**fields)


async def test_done_button_logs_today(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_good(today)]))
    status = entity_id("sensor", "good_id_status")
    days = entity_id("sensor", "good_id_days_since")
    assert hass.states.get(status).state == "overdue"
    assert hass.states.get(days).state == "2"

    await _press(hass, entity_id("button", "good_id_done"))

    assert is_done(entry.runtime_data.habits["good_id"], today)
    assert hass.states.get(status).state == "ok"
    assert hass.states.get(days).state == "0"

    # Pressing again does nothing (undo is a separate button).
    await _press(hass, entity_id("button", "good_id_done"))
    assert is_done(entry.runtime_data.habits["good_id"], today)


async def test_undo_today_removes_the_entry(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_good(today)]))

    await _press(hass, entity_id("button", "good_id_done"))
    await _press(hass, entity_id("button", "good_id_undo_today"))

    assert today not in entry.runtime_data.habits["good_id"].entries
    assert hass.states.get(entity_id("sensor", "good_id_status")).state == "overdue"


async def test_rest_button_sets_a_rest_day(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_good(today)]))

    await _press(hass, entity_id("button", "good_id_rest"))

    assert is_skip(entry.runtime_data.habits["good_id"], today)
    assert hass.states.get(entity_id("sensor", "good_id_status")).state == "rest"


async def test_plus_one_button_counts_up_a_numeric_habit(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    habit = _good(today, name="Water", target=2, unit="glasses", entries={})
    entry = await setup_entry(make_entry([habit]))
    progress = entity_id("sensor", "good_id_today_progress")

    await _press(hass, entity_id("button", "good_id_plus_one"))
    assert hass.states.get(progress).state == "1"
    assert not is_done(entry.runtime_data.habits["good_id"], today)

    await _press(hass, entity_id("button", "good_id_plus_one"))
    assert hass.states.get(progress).state == "2"
    assert value_on(entry.runtime_data.habits["good_id"], today) == 2
    assert is_done(entry.runtime_data.habits["good_id"], today)


async def test_plain_habits_have_no_plus_one_button(
    hass: HomeAssistant, make_entry, setup_entry
) -> None:
    today = dt_util.now().date()
    await setup_entry(make_entry([_good(today)]))
    assert er.async_get(hass).async_get_entity_id("button", DOMAIN, "good_id_plus_one") is None


async def test_slipped_button_logs_a_slip_and_resets_days_since(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    bad = Habit(id="bad_id", kind="bad", name="Sugar", start=today - timedelta(days=5))
    entry = await setup_entry(make_entry([bad]))
    assert hass.states.get(entity_id("sensor", "bad_id_days_since")).state == "5"

    await _press(hass, entity_id("button", "bad_id_slipped"))

    assert is_slip(entry.runtime_data.habits["bad_id"], today)
    assert hass.states.get(entity_id("sensor", "bad_id_days_since")).state == "0"
    assert hass.states.get(entity_id("sensor", "bad_id_status")).state == "slipped"
    assert hass.states.get(entity_id("sensor", "bad_id_clean_run")).state == "0"

    await _press(hass, entity_id("button", "bad_id_undo_today"))
    assert hass.states.get(entity_id("sensor", "bad_id_status")).state == "ok"
    assert hass.states.get(entity_id("sensor", "bad_id_days_since")).state == "5"
