"""Port of habit-tracker src/__tests__/numeric.test.ts."""

from dataclasses import replace
from datetime import date

from factories import NOW, TODAY, ago, make_habit

from custom_components.tracksince.logic.format import progress_text
from custom_components.tracksince.logic.models import Entry, Habit
from custom_components.tracksince.logic.schedule import (
    add_value,
    done_days,
    is_done,
    set_value,
    status,
    value_on,
)
from custom_components.tracksince.logic.scoring import habit_score
from custom_components.tracksince.logic.streaks import best_streak, current_streak


def make(**over: object) -> Habit:
    fields: dict[str, object] = {
        "name": "Water",
        "icon": "mdi:cup-water",
        "start": ago(30),
        "target": 8,
        "unit": "glasses",
    }
    fields.update(over)
    return make_habit(**fields)


def entry_of(h: Habit, day: date | None = None) -> Entry | None:
    return h.entries.get(day or ago(0))


# ---------- numeric habits ----------


def test_half_the_target_earns_half_the_points() -> None:
    h = make(entries={ago(1): Entry(value=4)})
    assert habit_score(h, TODAY) == 5


def test_rounds_partial_points() -> None:
    assert habit_score(make(entries={ago(1): Entry(value=1)}), TODAY) == 1  # 1.25
    assert habit_score(make(entries={ago(1): Entry(value=3)}), TODAY) == 4  # 3.75


def test_caps_points_at_the_target() -> None:
    assert habit_score(make(entries={ago(1): Entry(value=20)}), TODAY) == 10


def test_skips_and_zero_values_earn_nothing() -> None:
    h = make(entries={ago(1): Entry(skip=True), ago(2): Entry(value=0, note="x")})
    assert habit_score(h, TODAY) == 0


def test_is_done_only_when_the_target_is_reached() -> None:
    h = make(entries={ago(1): Entry(value=7), ago(2): Entry(value=8), ago(3): Entry(value=12)})
    assert is_done(h, ago(1)) is False
    assert is_done(h, ago(2)) is True
    assert is_done(h, ago(3)) is True
    assert done_days(h) == [ago(3), ago(2)]


def test_a_partial_day_today_leaves_the_habit_due_and_not_done() -> None:
    h = make(entries={ago(1): Entry(value=8), ago(0): Entry(value=3)})
    assert is_done(h, ago(0)) is False
    assert status(h, TODAY) == "due"


def test_streaks_count_only_full_days() -> None:
    h = make(
        entries={
            ago(0): Entry(value=8),
            ago(1): Entry(value=8),
            ago(2): Entry(value=5),  # partial breaks the chain
            ago(3): Entry(value=8),
            ago(4): Entry(value=8),
            ago(5): Entry(value=8),
        }
    )
    assert current_streak(h, TODAY) == 2
    assert best_streak(h, TODAY) == 3


def test_a_tick_without_a_value_on_a_numeric_habit_counts_as_the_full_target() -> None:
    h = make(entries={ago(1): Entry()})
    assert value_on(h, ago(1)) == 8
    assert is_done(h, ago(1)) is True
    assert habit_score(h, TODAY) == 10


def test_a_legacy_tick_keeps_full_points_after_the_habit_becomes_numeric() -> None:
    before = make(target=None, unit=None, entries={ago(1): Entry(), ago(2): Entry()})
    after = replace(before, target=5)
    assert habit_score(before, TODAY) == 20
    assert habit_score(after, TODAY) == 20
    assert len(done_days(after)) == 2


def test_non_numeric_habits_are_unchanged() -> None:
    h = make(target=None, entries={ago(1): Entry(), ago(2): Entry(value=3)})
    assert value_on(h, ago(1)) == 1
    assert habit_score(h, TODAY) == 20


def test_formats_progress_text() -> None:
    h = make(entries={ago(0): Entry(value=3)})
    assert progress_text(h, ago(0)) == "3/8 glasses"
    assert progress_text(make(unit=None), ago(0)) == "0/8"


# ---------- addValue / setValue ----------


def test_add_value_adds_and_stamps_at_for_today() -> None:
    e = entry_of(add_value(make(), ago(0), 1, NOW))
    assert e is not None
    assert e.value == 1
    assert e.at == NOW


def test_add_value_does_not_stamp_at_for_past_days() -> None:
    e = entry_of(add_value(make(), ago(2), 2, NOW), ago(2))
    assert e is not None
    assert e.at is None


def test_accumulates_and_clamps_at_zero_removing_the_entry() -> None:
    h = add_value(make(), ago(0), 5, NOW)
    h = add_value(h, ago(0), -2, NOW)
    e = entry_of(h)
    assert e is not None and e.value == 3
    h = add_value(h, ago(0), -10, NOW)
    assert entry_of(h) is None


def test_keeps_an_entry_with_a_note_when_it_reaches_zero() -> None:
    h = make(entries={ago(0): Entry(value=2, note="hot day")})
    e = entry_of(add_value(h, ago(0), -5, NOW))
    assert e is not None
    assert e.value == 0
    assert e.note == "hot day"


def test_building_on_a_legacy_tick_starts_from_the_target() -> None:
    h = make(entries={ago(0): Entry()})
    e = entry_of(add_value(h, ago(0), -3, NOW))
    assert e is not None and e.value == 5


def test_adding_replaces_a_rest_day_subtracting_does_not() -> None:
    h = make(entries={ago(0): Entry(skip=True)})
    assert add_value(h, ago(0), -1, NOW) is h
    e = entry_of(add_value(h, ago(0), 1, NOW))
    assert e is not None
    assert e.value == 1
    assert e.skip is False


def test_set_value_sets_an_exact_amount_and_0_removes() -> None:
    h = set_value(make(), ago(1), 6, NOW)
    e = entry_of(h, ago(1))
    assert e is not None and e.value == 6
    h = set_value(h, ago(1), 0, NOW)
    assert entry_of(h, ago(1)) is None


def test_set_value_rounds_halves_up_like_javascript() -> None:
    # Extra: Math.round(2.5) is 3 (Python's round() would give 2).
    e = entry_of(set_value(make(), ago(1), 2.5, NOW), ago(1))
    assert e is not None and e.value == 3
