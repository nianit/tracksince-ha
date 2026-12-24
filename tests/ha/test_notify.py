"""Reminders: scheduling, actionable notifications, button taps, snooze and clearing."""

import logging
from collections.abc import Callable
from datetime import date, datetime, time, timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.tracksince.logic.models import Entry, Habit, IntervalSchedule
from custom_components.tracksince.logic.schedule import is_done, is_slip, value_on

TODAY = date(2026, 12, 14)
ACTION_EVENT = "mobile_app_notification_action"


def at(hour: int, minute: int = 0) -> datetime:
    return dt_util.start_of_local_day(TODAY) + timedelta(hours=hour, minutes=minute)


def _good(**over) -> Habit:
    fields = {
        "id": "good_id",
        "kind": "good",
        "name": "Stretch",
        "start": TODAY - timedelta(days=5),
        "schedule": IntervalSchedule(1),
        "reminders": [time(8, 0)],
    }
    return Habit(**{**fields, **over})


def _bad(**over) -> Habit:
    fields = {
        "id": "bad_id",
        "kind": "bad",
        "name": "Sugar",
        "start": TODAY - timedelta(days=5),
        "reminders": [time(20, 0)],
    }
    return Habit(**{**fields, **over})


def _button(habit_id: str, button: str, day: date = TODAY) -> dict[str, str]:
    return {"action": f"TRACKSINCE_{button}_{habit_id}_{day.isoformat()}"}


@pytest.fixture
def phone(hass: HomeAssistant) -> Callable[[], tuple[str, list]]:
    """A Companion app device called "Pixel" with a registered ``notify.mobile_app_pixel``."""

    def _make() -> tuple[str, list]:
        mobile = MockConfigEntry(domain="mobile_app", title="Pixel", data={"device_name": "Pixel"})
        mobile.add_to_hass(hass)
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=mobile.entry_id, identifiers={("mobile_app", "pixel")}, name="Pixel"
        )
        return device.id, async_mock_service(hass, "notify", "mobile_app_pixel")

    return _make


async def _advance(hass: HomeAssistant, freezer: FrozenDateTimeFactory, to: datetime) -> None:
    freezer.move_to(to)
    async_fire_time_changed(hass, to)
    await hass.async_block_till_done()


async def _setup(hass, freezer, make_entry, setup_entry, habits, device_ids, now=None, **options):
    freezer.move_to(now or at(6))
    # Celebrations are tested in test_milestones; here they would add calls of their own.
    entry = make_entry(
        habits,
        options={"notify_devices": device_ids, "celebrate_milestones": False, **options},
    )
    return await setup_entry(entry)


async def test_reminder_is_sent_with_title_buttons_and_tag(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])

    await _advance(hass, freezer, at(7, 59))
    assert calls == []
    await _advance(hass, freezer, at(8))

    assert len(calls) == 1
    data = calls[0].data
    assert data["title"] == "Stretch"
    assert data["message"] == "Due today"
    assert data["data"]["tag"] == "tracksince_good_id"
    assert data["data"]["group"] == "tracksince"
    assert data["data"]["channel"] == "TrackSince"
    assert data["data"]["actions"] == [
        {"action": "TRACKSINCE_DONE_good_id_2026-12-14", "title": "Done"},
        {"action": "TRACKSINCE_REST_good_id_2026-12-14", "title": "Rest"},
        {"action": "TRACKSINCE_SNOOZE_good_id_2026-12-14", "title": "Snooze 1 h"},
    ]

    # The next reminder is the one tomorrow, not another one today.
    await _advance(hass, freezer, at(12))
    assert len(calls) == 1
    # Pass midnight first (it reschedules), as real time would.
    await _advance(hass, freezer, at(0) + timedelta(days=1, seconds=6))
    assert len(calls) == 1
    await _advance(hass, freezer, at(8) + timedelta(days=1))
    assert len(calls) == 2


async def test_swedish_texts_follow_the_ha_language(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    hass.config.language = "sv"
    device_id, calls = phone()
    await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])
    await _advance(hass, freezer, at(8))

    assert calls[0].data["message"] == "Ska göras idag"
    assert [a["title"] for a in calls[0].data["data"]["actions"]] == [
        "Klar",
        "Vilodag",
        "Snooza 1 h",
    ]


async def test_numeric_and_bad_habits_get_their_own_buttons(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    habits = [_good(id="water_id", name="Water", target=3, unit="glasses"), _bad()]
    await _setup(hass, freezer, make_entry, setup_entry, habits, [device_id])

    await _advance(hass, freezer, at(8))
    titles = [a["title"] for a in calls[0].data["data"]["actions"]]
    assert titles == ["+1", "Done", "Snooze 1 h"]

    await _advance(hass, freezer, at(20))
    assert calls[1].data["title"] == "Sugar: 5 days clean"
    assert [a["title"] for a in calls[1].data["data"]["actions"]] == [
        "Still clean ✓",
        "Slipped",
        "Snooze 1 h",
    ]


async def test_not_sent_when_done_in_the_meantime(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    entry = await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])

    hass.bus.async_fire(ACTION_EVENT, _button("good_id", "DONE"))
    await hass.async_block_till_done()
    assert is_done(entry.runtime_data.habits["good_id"], TODAY)
    calls.clear()  # the clear notification of the tap

    await _advance(hass, freezer, at(8))
    assert calls == []


async def test_done_tap_logs_the_habit_and_clears_the_notification(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    entry = await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])
    await _advance(hass, freezer, at(8))
    logged = []
    hass.bus.async_listen("tracksince_logged", logged.append)

    hass.bus.async_fire(ACTION_EVENT, _button("good_id", "DONE"))
    await hass.async_block_till_done()

    assert is_done(entry.runtime_data.habits["good_id"], TODAY)
    assert len(logged) == 1
    assert logged[0].data["action"] == "done"
    assert len(calls) == 2
    assert calls[1].data["message"] == "clear_notification"
    assert calls[1].data["data"] == {"tag": "tracksince_good_id"}


async def test_rest_tap_marks_a_rest_day(hass, freezer, make_entry, setup_entry, phone) -> None:
    device_id, calls = phone()
    entry = await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])

    hass.bus.async_fire(ACTION_EVENT, _button("good_id", "REST"))
    await hass.async_block_till_done()

    assert entry.runtime_data.habits["good_id"].entries[TODAY].skip
    assert calls[-1].data["message"] == "clear_notification"


async def test_plus_tap_adds_one_and_done_sets_the_target(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, _calls = phone()
    habit = _good(id="water_id", name="Water", target=3, unit="glasses")
    entry = await _setup(hass, freezer, make_entry, setup_entry, [habit], [device_id])
    runtime = entry.runtime_data

    hass.bus.async_fire(ACTION_EVENT, _button("water_id", "PLUS"))
    await hass.async_block_till_done()
    assert value_on(runtime.habits["water_id"], TODAY) == 1

    hass.bus.async_fire(ACTION_EVENT, _button("water_id", "DONE"))
    await hass.async_block_till_done()
    assert value_on(runtime.habits["water_id"], TODAY) == 3


async def test_slip_tap_logs_a_slip_and_clean_changes_nothing(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    entry = await _setup(hass, freezer, make_entry, setup_entry, [_bad()], [device_id])
    runtime = entry.runtime_data

    hass.bus.async_fire(ACTION_EVENT, _button("bad_id", "CLEAN"))
    await hass.async_block_till_done()
    assert runtime.habits["bad_id"].entries == {}

    hass.bus.async_fire(ACTION_EVENT, _button("bad_id", "SLIP"))
    await hass.async_block_till_done()
    assert is_slip(runtime.habits["bad_id"], TODAY)
    assert calls[-1].data["message"] == "clear_notification"


async def test_snooze_sends_again_after_an_hour_if_still_due(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])
    await _advance(hass, freezer, at(8))
    assert len(calls) == 1

    hass.bus.async_fire(ACTION_EVENT, _button("good_id", "SNOOZE"))
    await hass.async_block_till_done()
    await _advance(hass, freezer, at(8, 59))
    assert len(calls) == 1
    await _advance(hass, freezer, at(9))
    assert len(calls) == 2
    assert calls[1].data["title"] == "Stretch"
    assert calls[1].data["data"]["actions"][0]["title"] == "Done"


async def test_snooze_is_skipped_when_done_meanwhile(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    entry = await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])
    await _advance(hass, freezer, at(8))

    hass.bus.async_fire(ACTION_EVENT, _button("good_id", "SNOOZE"))
    await hass.async_block_till_done()
    hass.bus.async_fire(ACTION_EVENT, _button("good_id", "DONE"))
    await hass.async_block_till_done()
    assert is_done(entry.runtime_data.habits["good_id"], TODAY)
    sent = len(calls)

    await _advance(hass, freezer, at(9, 1))
    assert len(calls) == sent


async def test_partial_amount_keeps_the_snooze_and_reaching_the_target_clears_it(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    habit = _good(id="water_id", name="Water", target=3, unit="glasses")
    await _setup(hass, freezer, make_entry, setup_entry, [habit], [device_id])
    await _advance(hass, freezer, at(8))
    hass.bus.async_fire(ACTION_EVENT, _button("water_id", "SNOOZE"))
    hass.bus.async_fire(ACTION_EVENT, _button("water_id", "PLUS"))
    await hass.async_block_till_done()
    assert len(calls) == 1  # 1/3: nothing cleared

    await _advance(hass, freezer, at(9))
    assert len(calls) == 2  # the snoozed reminder still arrives

    hass.bus.async_fire(ACTION_EVENT, _button("water_id", "SNOOZE"))
    hass.bus.async_fire(ACTION_EVENT, _button("water_id", "DONE"))
    await hass.async_block_till_done()
    assert calls[-1].data["message"] == "clear_notification"
    sent = len(calls)
    await _advance(hass, freezer, at(10, 1))
    assert len(calls) == sent


async def test_logging_by_another_route_clears_the_notification(
    hass, freezer, make_entry, setup_entry, phone, entity_id
) -> None:
    device_id, calls = phone()
    entry = await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])
    await _advance(hass, freezer, at(8))

    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": entity_id("button", "good_id_done")},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert is_done(entry.runtime_data.habits["good_id"], TODAY)
    assert calls[-1].data["message"] == "clear_notification"
    assert calls[-1].data["data"]["tag"] == "tracksince_good_id"


async def test_undo_does_not_clear(
    hass, freezer, make_entry, setup_entry, phone, entity_id
) -> None:
    device_id, calls = phone()
    habit = _good(entries={TODAY: Entry()})
    await _setup(hass, freezer, make_entry, setup_entry, [habit], [device_id])

    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id("button", "good_id_undo_today")}, blocking=True
    )
    await hass.async_block_till_done()
    assert calls == []


async def test_other_integrations_and_unknown_actions_are_ignored(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    entry = await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])

    for action in (
        "URI",
        "OTHER_DONE_good_id_2026-12-14",
        "TRACKSINCE_DONE_unknown_id_2026-12-14",
        "TRACKSINCE_DONE_good_id_garbage",
        "TRACKSINCE_PLUS_good_id_2026-12-14",  # +1 on a habit without a target
    ):
        hass.bus.async_fire(ACTION_EVENT, {"action": action})
    hass.bus.async_fire(ACTION_EVENT, {})
    await hass.async_block_till_done()

    assert entry.runtime_data.habits["good_id"].entries == {}
    assert calls == []


async def test_a_stale_done_tap_logs_that_earlier_day(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, _calls = phone()
    entry = await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])
    yesterday = TODAY - timedelta(days=1)

    hass.bus.async_fire(ACTION_EVENT, _button("good_id", "DONE", yesterday))
    await hass.async_block_till_done()
    habit = entry.runtime_data.habits["good_id"]
    assert is_done(habit, yesterday)
    assert TODAY not in habit.entries

    # A future day, and +1/snooze on an old day, are ignored.
    hass.bus.async_fire(ACTION_EVENT, _button("good_id", "DONE", TODAY + timedelta(days=1)))
    await hass.async_block_till_done()
    assert TODAY + timedelta(days=1) not in entry.runtime_data.habits["good_id"].entries


async def test_no_devices_does_not_crash_and_warns_once(
    hass, freezer, make_entry, setup_entry, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING)
    await _setup(hass, freezer, make_entry, setup_entry, [_good()], [])

    await _advance(hass, freezer, at(8))
    await _advance(hass, freezer, at(8) + timedelta(days=1))
    assert caplog.text.count("No mobile app notify service") == 1


async def test_device_without_a_notify_service_is_skipped(
    hass, freezer, make_entry, setup_entry, phone, caplog
) -> None:
    device_id, calls = phone()
    hass.services.async_remove("notify", "mobile_app_pixel")
    await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])

    await _advance(hass, freezer, at(8))
    assert calls == []
    assert "No mobile app notify service" in caplog.text


async def test_notifications_can_be_turned_off(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    await _setup(
        hass, freezer, make_entry, setup_entry, [_good()], [device_id], notifications_enabled=False
    )
    await _advance(hass, freezer, at(8))
    assert calls == []


async def test_timers_are_cancelled_on_unload(
    hass, freezer, make_entry, setup_entry, phone
) -> None:
    device_id, calls = phone()
    entry = await _setup(hass, freezer, make_entry, setup_entry, [_good()], [device_id])

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    await _advance(hass, freezer, at(8))
    assert calls == []
