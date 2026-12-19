"""One-tap day mutations used by buttons and the to-do list."""

from factories import NOW, TODAY, ago, make_habit

from custom_components.tracksince.logic.models import Entry
from custom_components.tracksince.logic.mutations import (
    add_one,
    mark_done,
    mark_rest,
    mark_slip,
    record_slip,
    undo_day,
)
from custom_components.tracksince.logic.schedule import is_done, is_skip, is_slip, value_on


def test_mark_done_logs_today_and_is_idempotent() -> None:
    habit = make_habit()
    done = mark_done(habit, TODAY, NOW)
    assert is_done(done, TODAY)
    assert done.entries[TODAY].at == NOW
    assert mark_done(done, TODAY, NOW) is done


def test_mark_done_replaces_a_rest_day() -> None:
    habit = make_habit(skip=[0])
    done = mark_done(habit, TODAY, NOW)
    assert is_done(done, TODAY)
    assert not is_skip(done, TODAY)


def test_mark_done_sets_numeric_habit_to_target() -> None:
    habit = make_habit(target=8, unit="glasses", entries={TODAY: Entry(value=3)})
    done = mark_done(habit, TODAY, NOW)
    assert value_on(done, TODAY) == 8
    assert is_done(done, TODAY)
    assert mark_done(done, TODAY, NOW) is done


def test_mark_rest_replaces_done_and_is_idempotent() -> None:
    habit = make_habit(log=[0])
    rested = mark_rest(habit, TODAY)
    assert is_skip(rested, TODAY)
    assert not is_done(rested, TODAY)
    assert mark_rest(rested, TODAY) is rested


def test_mark_slip_keeps_an_existing_slip() -> None:
    habit = make_habit(kind="bad")
    slipped = mark_slip(habit, TODAY, NOW)
    assert is_slip(slipped, TODAY)
    detailed = slipped.entries[TODAY]
    assert detailed.at == NOW
    again = mark_slip(slipped, TODAY, NOW)
    assert again is slipped


def test_add_one_only_for_numeric_habits() -> None:
    numeric = make_habit(target=8, unit="glasses")
    assert value_on(add_one(numeric, TODAY, NOW), TODAY) == 1
    assert value_on(add_one(add_one(numeric, TODAY, NOW), TODAY, NOW), TODAY) == 2
    plain = make_habit()
    assert add_one(plain, TODAY, NOW) is plain


def test_undo_day_removes_the_entry_and_ignores_empty_days() -> None:
    habit = make_habit(log=[0, 1])
    undone = undo_day(habit, TODAY, NOW)
    assert TODAY not in undone.entries
    assert ago(1) in undone.entries
    assert undo_day(undone, TODAY, NOW) is undone


def test_record_slip_without_details_keeps_an_existing_slip() -> None:
    habit = make_habit(kind="bad", entries={TODAY: Entry(trigger="Stress")})
    assert record_slip(habit, TODAY, NOW) is habit
    assert is_slip(record_slip(make_habit(kind="bad"), TODAY, NOW), TODAY)
    assert record_slip(habit, TODAY, NOW, trigger="  ", note="") is habit


def test_record_slip_adds_trigger_and_note_to_a_slip() -> None:
    habit = make_habit(kind="bad", entries={ago(1): Entry()})
    slipped = record_slip(habit, ago(1), NOW, trigger=" Stress ", note="Long day")
    entry = slipped.entries[ago(1)]
    assert (entry.trigger, entry.note, entry.at) == ("Stress", "Long day", None)
    today_slip = record_slip(habit, TODAY, NOW, note="Late")
    assert today_slip.entries[TODAY].at == NOW
