"""Dict round-trips for storage (new for the Python port; Jest covered this in migrate/storage)."""

import json
from datetime import date, datetime, time, timedelta, timezone

import pytest
from factories import ago, make_habit

from custom_components.tracksince.logic.models import (
    Entry,
    IntervalSchedule,
    PerWeekSchedule,
    WeekdaysSchedule,
    definition_to_dict,
    entry_from_dict,
    entry_to_dict,
    habit_from_dicts,
    history_from_dict,
    history_to_dict,
    schedule_from_dict,
    schedule_to_dict,
)


@pytest.mark.parametrize(
    "schedule",
    [IntervalSchedule(3), WeekdaysSchedule((0, 2, 4)), PerWeekSchedule(2)],
)
def test_schedule_round_trip(schedule: object) -> None:
    data = schedule_to_dict(schedule)  # type: ignore[arg-type]
    assert json.loads(json.dumps(data)) == data
    assert schedule_from_dict(data) == schedule


def test_schedule_from_dict_sorts_and_dedupes_weekdays() -> None:
    assert schedule_from_dict({"type": "weekdays", "days": [4, 0, 4]}) == WeekdaysSchedule((0, 4))


def test_unknown_schedule_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="schedule"):
        schedule_from_dict({"type": "monthly"})


def test_entry_round_trip_with_every_field() -> None:
    tz = timezone(timedelta(hours=2))
    entry = Entry(value=3, note="hot", trigger="Stress", at=datetime(2026, 10, 7, 9, 5, tzinfo=tz))
    data = entry_to_dict(entry)
    assert data == {
        "value": 3,
        "note": "hot",
        "trigger": "Stress",
        "at": "2026-10-07T09:05:00+02:00",
    }
    assert entry_from_dict(json.loads(json.dumps(data))) == entry


def test_plain_tick_and_rest_day_serialise_minimally() -> None:
    assert entry_to_dict(Entry()) == {}
    assert entry_to_dict(Entry(skip=True)) == {"skip": True}
    assert entry_from_dict({}) == Entry()
    assert entry_from_dict({"skip": True}) == Entry(skip=True)


def test_history_round_trip() -> None:
    h = make_habit(
        entries={
            ago(2): Entry(),
            ago(1): Entry(skip=True),
            ago(0): Entry(value=4, at=datetime(2026, 10, 7, 12, 0)),
        },
        milestones={7: ago(1), 1: ago(5)},
    )
    data = history_to_dict(h)
    assert list(data["entries"]) == ["2026-10-05", "2026-10-06", "2026-10-07"]
    assert data["milestones"] == {"1": "2026-10-02", "7": "2026-10-06"}
    entries, milestones = history_from_dict(json.loads(json.dumps(data)))
    assert entries == h.entries
    assert milestones == h.milestones


def test_empty_history() -> None:
    assert history_from_dict({}) == ({}, {})


def test_definition_round_trip() -> None:
    h = make_habit(
        name="Water",
        icon="mdi:cup-water",
        points=5,
        start=date(2026, 9, 1),
        schedule=WeekdaysSchedule((0, 1, 2, 3, 4)),
        target=8,
        unit="glasses",
        archived=True,
        order=3,
        category="Health",
        reason="Feel better",
        cost_per_day=2.5,
        minutes_per_day=10,
        reminders=[time(8, 0), time(18, 30)],
    )
    data = definition_to_dict(h)
    assert data["reminders"] == ["08:00", "18:30"]
    assert data["start"] == "2026-09-01"
    again = habit_from_dicts("h1", json.loads(json.dumps(data)))
    assert again == h


def test_definition_omits_unset_optional_fields() -> None:
    data = definition_to_dict(make_habit(start=date(2026, 9, 1)))
    for key in ("target", "unit", "category", "reason", "cost_per_day", "minutes_per_day"):
        assert key not in data


def test_habit_from_dicts_attaches_history() -> None:
    source = make_habit(entries={ago(0): Entry()}, milestones={1: ago(0)})
    habit = habit_from_dicts("h1", definition_to_dict(source), history_to_dict(source))
    assert habit == source


def test_habit_without_a_target_drops_the_unit() -> None:
    # Replaces the Jest "applyValues drops numeric fields when there is no target".
    definition = {
        "kind": "good",
        "name": "Stretch",
        "start": "2026-10-07",
        "unit": "x",
        "schedule": {"type": "interval", "every": 1},
    }
    habit = habit_from_dicts("s", definition)
    assert habit.target is None
    assert habit.unit is None


def test_habit_from_dicts_applies_defaults() -> None:
    habit = habit_from_dicts("s", {"kind": "bad", "name": "Sugar", "start": "2026-10-07"})
    assert habit.points == 1
    assert habit.schedule == IntervalSchedule(1)
    assert habit.entries == {}
    assert habit.reminders == []
    assert habit.archived is False


def test_unknown_kind_is_rejected() -> None:
    with pytest.raises(ValueError, match="kind"):
        habit_from_dicts("s", {"kind": "neutral", "name": "x", "start": "2026-10-07"})
