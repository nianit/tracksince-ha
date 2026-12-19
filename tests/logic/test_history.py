"""Plain-data history used by the get_history action."""

from datetime import datetime

from factories import NOW, TODAY, ago, make_habit

from custom_components.tracksince.logic.history import entry_type, history_entries
from custom_components.tracksince.logic.models import Entry


def test_good_habit_entries_are_oldest_first_with_types() -> None:
    habit = make_habit(log=[5, 1], skip=[3])
    assert history_entries(habit) == [
        {"day": ago(5).isoformat(), "type": "done"},
        {"day": ago(3).isoformat(), "type": "rest"},
        {"day": ago(1).isoformat(), "type": "done"},
    ]


def test_range_is_inclusive_and_both_ends_are_optional() -> None:
    habit = make_habit(log=[5, 3, 1])
    days = [item["day"] for item in history_entries(habit, ago(3), ago(1))]
    assert days == [ago(3).isoformat(), ago(1).isoformat()]
    assert len(history_entries(habit, start=ago(3))) == 2
    assert len(history_entries(habit, end=ago(3))) == 2


def test_numeric_habit_has_values_and_partial_days() -> None:
    habit = make_habit(
        target=3, unit="glasses", entries={ago(1): Entry(value=3), TODAY: Entry(value=1)}
    )
    assert history_entries(habit) == [
        {"day": ago(1).isoformat(), "type": "done", "value": 3},
        {"day": TODAY.isoformat(), "type": "partial", "value": 1},
    ]


def test_slips_carry_trigger_note_and_timestamp() -> None:
    entry = Entry(trigger="Stress", note="Long day", at=NOW)
    habit = make_habit(kind="bad", entries={TODAY: entry, ago(2): Entry()})
    first, second = history_entries(habit)
    assert first == {"day": ago(2).isoformat(), "type": "slip"}
    assert second == {
        "day": TODAY.isoformat(),
        "type": "slip",
        "trigger": "Stress",
        "note": "Long day",
        "at": datetime(2026, 10, 7, 12, 0).isoformat(),
    }


def test_entry_type() -> None:
    assert entry_type(make_habit(kind="bad", log=[0]), TODAY) == "slip"
    assert entry_type(make_habit(skip=[0]), TODAY) == "rest"
