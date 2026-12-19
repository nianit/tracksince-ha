"""At midnight the statuses and days since move on to the new day."""

from datetime import date, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.tracksince.logic.models import Entry, Habit, IntervalSchedule


async def test_status_and_days_since_change_after_midnight(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, make_entry, setup_entry, entity_id
) -> None:
    today = date(2026, 12, 10)
    freezer.move_to(dt_util.start_of_local_day(today) + timedelta(hours=12))

    habit = Habit(
        id="good_id",
        kind="good",
        name="Stretch",
        start=today - timedelta(days=10),
        schedule=IntervalSchedule(2),
        entries={today - timedelta(days=1): Entry()},
    )
    bad = Habit(id="bad_id", kind="bad", name="Sugar", start=today - timedelta(days=3))
    entry = await setup_entry(make_entry([habit, bad]))
    todo = entity_id("todo", f"{entry.entry_id}_today")

    assert hass.states.get(entity_id("sensor", "good_id_days_since")).state == "1"
    assert hass.states.get(entity_id("sensor", "good_id_status")).state == "ok"
    assert hass.states.get(entity_id("sensor", "bad_id_days_since")).state == "3"
    assert hass.states.get(todo).state == "0"

    # Past midnight (the refresh runs five seconds after it).
    after_midnight = dt_util.start_of_local_day(today + timedelta(days=1)) + timedelta(seconds=6)
    freezer.move_to(after_midnight)
    async_fire_time_changed(hass, after_midnight)
    await hass.async_block_till_done()

    assert hass.states.get(entity_id("sensor", "good_id_days_since")).state == "2"
    assert hass.states.get(entity_id("sensor", "good_id_status")).state == "due"
    assert hass.states.get(entity_id("sensor", "bad_id_days_since")).state == "4"
    # The habit is now due, so it appears on the new day's to-do list.
    assert hass.states.get(todo).state == "1"
