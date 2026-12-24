"""Bad habits: savings and logging a slip."""

from datetime import date

from factories import NOW, TODAY, make_habit

from custom_components.tracksince.logic.badhabits import log_slip, savings
from custom_components.tracksince.logic.models import Entry, Habit


def make(**over: object) -> Habit:
    fields: dict[str, object] = {
        "id": "b1",
        "kind": "bad",
        "name": "Sugar",
        "points": 2,
        "start": date(2026, 9, 27),
    }
    fields.update(over)
    return make_habit(**fields)


# ---------- savings ----------


def test_savings_multiplies_clean_days_by_cost_and_minutes() -> None:
    h = make(
        start=date(2026, 9, 27),
        cost_per_day=30,
        minutes_per_day=20,
        entries={date(2026, 10, 2): Entry()},
    )
    # 10 days since start, 1 slip -> 9 clean days
    s = savings(h, TODAY)
    assert (s.money, s.minutes) == (270, 180)


def test_savings_is_zero_when_unset() -> None:
    s = savings(make(), TODAY)
    assert (s.money, s.minutes) == (0, 0)


# ---------- logSlip ----------


def test_log_slip_stamps_at_trigger_and_note_for_today() -> None:
    h = log_slip(make(), TODAY, NOW, trigger=" Stress ", note=" long day ")
    assert h.entries[TODAY] == Entry(at=NOW, trigger="Stress", note="long day")


def test_log_slip_omits_at_for_a_past_day_and_empty_fields() -> None:
    h = log_slip(make(), date(2026, 10, 3), NOW, trigger="", note="  ")
    assert h.entries[date(2026, 10, 3)] == Entry()


def test_log_slip_does_not_touch_the_original() -> None:
    original = make()
    out = log_slip(original, date(2026, 10, 3), NOW, trigger="Tired")
    assert original.entries == {}
    assert out.entries[date(2026, 10, 3)] == Entry(trigger="Tired")
