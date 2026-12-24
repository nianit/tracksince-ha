"""Sensors per habit and per person."""

from dataclasses import replace
from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.tracksince.const import DOMAIN
from custom_components.tracksince.logic.models import Entry, Habit


def _good(today, **over) -> Habit:
    fields = {
        "id": "good_id",
        "kind": "good",
        "name": "Stretch",
        "start": today - timedelta(days=10),
        "points": 10,
        "entries": {today - timedelta(days=1): Entry(), today - timedelta(days=2): Entry()},
    }
    fields.update(over)
    return Habit(**fields)


def _bad(today) -> Habit:
    return Habit(id="bad_id", kind="bad", name="Sugar", start=today - timedelta(days=5), points=2)


async def test_good_habit_sensors(hass: HomeAssistant, make_entry, setup_entry, entity_id) -> None:
    today = dt_util.now().date()
    await setup_entry(make_entry([_good(today)]))

    days = hass.states.get(entity_id("sensor", "good_id_days_since"))
    assert days.state == "1"
    assert days.attributes["unit_of_measurement"] == "d"
    assert days.attributes["state_class"] == "measurement"

    status = hass.states.get(entity_id("sensor", "good_id_status"))
    assert status.state == "due"  # every day, last done yesterday
    assert status.attributes["options"] == ["ok", "due", "overdue", "slipped", "rest"]

    assert hass.states.get(entity_id("sensor", "good_id_current_streak")).state == "2"
    assert hass.states.get(entity_id("sensor", "good_id_best_streak")).state == "2"
    assert (
        hass.states.get(entity_id("sensor", "good_id_points")).state == "25"
    )  # 2 x 10 + 5 for the 1 day milestone

    registry = er.async_get(hass)
    # A plain habit has no progress sensor, and no bad-habit sensors.
    assert registry.async_get_entity_id("sensor", DOMAIN, "good_id_today_progress") is None
    assert registry.async_get_entity_id("sensor", DOMAIN, "good_id_clean_run") is None


async def test_bad_habit_sensors(hass: HomeAssistant, make_entry, setup_entry, entity_id) -> None:
    today = dt_util.now().date()
    await setup_entry(make_entry([_bad(today)]))

    assert hass.states.get(entity_id("sensor", "bad_id_days_since")).state == "5"
    assert hass.states.get(entity_id("sensor", "bad_id_status")).state == "ok"
    assert hass.states.get(entity_id("sensor", "bad_id_clean_run")).state == "5"
    assert hass.states.get(entity_id("sensor", "bad_id_best_run")).state == "5"
    # 5 clean days x 2 points, plus the bonus for the 1 and 3 day milestones (2 x 1/2 + 2 x 3/2).
    assert hass.states.get(entity_id("sensor", "bad_id_points")).state == "14"
    assert er.async_get(hass).async_get_entity_id("sensor", DOMAIN, "bad_id_current_streak") is None


async def test_savings_sensors_only_when_cost_or_time_is_set(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    hass.config.currency = "SEK"
    saver = replace(_bad(today), cost_per_day=30, minutes_per_day=30)
    plain = replace(_bad(today), id="plain_id", name="Snus")
    await setup_entry(make_entry([saver, plain]))

    money = hass.states.get(entity_id("sensor", "bad_id_money_saved"))
    assert float(money.state) == 150  # 5 clean days x 30
    assert money.attributes["unit_of_measurement"] == "SEK"
    time = hass.states.get(entity_id("sensor", "bad_id_time_saved"))
    assert float(time.state) == 2.5  # 150 minutes
    assert time.attributes["unit_of_measurement"] == "h"

    registry = er.async_get(hass)
    for key in ("money_saved", "time_saved"):
        assert registry.async_get_entity_id("sensor", DOMAIN, f"plain_id_{key}") is None


async def test_numeric_habit_has_a_progress_sensor_in_its_unit(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    habit = _good(today, name="Water", target=8, unit="glasses", entries={today: Entry(value=3)})
    await setup_entry(make_entry([habit]))

    progress = hass.states.get(entity_id("sensor", "good_id_today_progress"))
    assert progress.state == "3"
    assert progress.attributes["unit_of_measurement"] == "glasses"


async def test_rest_day_shows_as_rest_status(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    await setup_entry(make_entry([_good(today, entries={today: Entry(skip=True)})]))

    assert hass.states.get(entity_id("sensor", "good_id_status")).state == "rest"


async def test_person_sensors(hass: HomeAssistant, make_entry, setup_entry, entity_id) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_good(today), _bad(today)]))

    # 25 points for the good habit + 14 for the bad one = 39 points: level 1.
    assert hass.states.get(entity_id("sensor", f"{entry.entry_id}_total_score")).state == "39"
    assert hass.states.get(entity_id("sensor", f"{entry.entry_id}_level")).state == "1"


async def test_each_habit_has_its_own_device(hass: HomeAssistant, make_entry, setup_entry) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_good(today), _bad(today)]))

    registry = dr.async_get(hass)
    habit_device = registry.async_get_device_by_identifier((DOMAIN, "good_id"), entry.entry_id)
    assert habit_device is not None
    assert habit_device.name == "Stretch"
    assert registry.async_get_device_by_identifier((DOMAIN, "bad_id"), entry.entry_id) is not None
    assert (
        registry.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
        is not None
    )


async def test_archived_habits_have_no_entities(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry([_good(today), _bad(today)]))
    assert hass.states.get(entity_id("sensor", "bad_id_days_since")) is not None

    # Archive the bad habit: the entry reloads and the habit's device and entities are removed.
    subentry = entry.subentries["bad_id"]
    hass.config_entries.async_update_subentry(
        entry, subentry, data={**subentry.data, "archived": True}
    )
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    assert registry.async_get_entity_id("sensor", DOMAIN, "bad_id_days_since") is None
    assert registry.async_get_entity_id("button", DOMAIN, "bad_id_slipped") is None
    assert (
        dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "bad_id"), entry.entry_id)
        is None
    )
    assert registry.async_get_entity_id("sensor", DOMAIN, "good_id_days_since") is not None
