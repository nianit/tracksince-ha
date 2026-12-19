"""The person's history calendar."""

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.tracksince.logic.models import Entry, Habit


def _habits(today) -> list[Habit]:
    start = today - timedelta(days=20)
    yesterday = today - timedelta(days=1)
    return [
        Habit(
            id="good_id",
            kind="good",
            name="Stretch",
            start=start,
            entries={
                yesterday: Entry(),
                today - timedelta(days=3): Entry(skip=True),
            },
        ),
        Habit(
            id="bad_id",
            kind="bad",
            name="Sugar",
            start=start,
            entries={yesterday: Entry(trigger="Stress", note="Long day")},
        ),
        Habit(
            id="water_id",
            kind="good",
            name="Water",
            start=start,
            target=8,
            unit="glasses",
            entries={yesterday: Entry(value=8), today - timedelta(days=2): Entry(value=3)},
        ),
        Habit(
            id="old_id",
            kind="good",
            name="Old",
            start=start,
            archived=True,
            entries={today - timedelta(days=4): Entry()},
        ),
    ]


async def _events(hass: HomeAssistant, entity_id: str, first, last) -> list[dict]:
    """Events from ``first`` (00:00) to the start of the day after ``last``."""
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": entity_id,
            "start_date_time": dt_util.start_of_local_day(first).isoformat(),
            "end_date_time": dt_util.start_of_local_day(last + timedelta(days=1)).isoformat(),
        },
        blocking=True,
        return_response=True,
    )
    return result[entity_id]["events"]


async def test_get_events_returns_the_history_as_all_day_events(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry(_habits(today)))
    calendar = entity_id("calendar", f"{entry.entry_id}_history")

    events = await _events(hass, calendar, today - timedelta(days=10), today)

    by_summary = {event["summary"]: event for event in events}
    assert set(by_summary) == {
        "✓ Stretch",
        "💤 Stretch",
        "✕ Sugar",
        "✓ Water",  # the partial 3/8 day is not a done day
        "✓ Old",  # archived habits keep their history
    }
    yesterday = today - timedelta(days=1)
    assert by_summary["✓ Stretch"]["start"] == yesterday.isoformat()
    assert by_summary["✓ Stretch"]["end"] == today.isoformat()
    assert by_summary["💤 Stretch"]["start"] == (today - timedelta(days=3)).isoformat()
    assert by_summary["✕ Sugar"]["description"] == "Stress\nLong day"
    assert by_summary["✓ Water"]["description"] == "8/8 glasses"


async def test_get_events_respects_the_requested_range(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry(_habits(today)))
    calendar = entity_id("calendar", f"{entry.entry_id}_history")
    yesterday = today - timedelta(days=1)

    only_yesterday = await _events(hass, calendar, yesterday, yesterday)
    assert {event["summary"] for event in only_yesterday} == {"✓ Stretch", "✕ Sugar", "✓ Water"}

    assert await _events(hass, calendar, today, today) == []


async def test_calendar_state_is_off_and_follows_new_logs(
    hass: HomeAssistant, make_entry, setup_entry, entity_id
) -> None:
    today = dt_util.now().date()
    entry = await setup_entry(make_entry(_habits(today)))
    calendar = entity_id("calendar", f"{entry.entry_id}_history")
    assert hass.states.get(calendar).state == "off"

    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id("button", "good_id_done")}, blocking=True
    )
    await hass.async_block_till_done()

    todays = await _events(hass, calendar, today, today)
    assert [event["summary"] for event in todays] == ["✓ Stretch"]
