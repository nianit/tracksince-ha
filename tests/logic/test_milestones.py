"""Milestones, bonus points and celebration texts."""

from dataclasses import replace
from datetime import date

from factories import TODAY, ago, make_habit

from custom_components.tracksince.logic.milestones import (
    MILESTONE_LEVELS,
    Award,
    NextMilestone,
    award_milestones,
    milestone_bonus,
    milestone_label,
    new_awards,
    next_milestone,
)
from custom_components.tracksince.logic.models import (
    Entry,
    Habit,
    IntervalSchedule,
    PerWeekSchedule,
    WeekdaysSchedule,
)
from custom_components.tracksince.logic.scoring import habit_score, total_score


def make(**over: object) -> Habit:
    over.setdefault("start", ago(400))
    return make_habit(**over)


def streak(n: int, **over: object) -> Habit:
    """A good habit done on each of the last ``n`` days (today included): current streak n."""
    return make(entries={ago(i): Entry() for i in range(n)}, **over)


def clean(n: int, **over: object) -> Habit:
    """A bad habit whose last slip was ``n`` days ago (days clean = n)."""
    over.setdefault("start", ago(n + 30))
    return make(kind="bad", entries={ago(n): Entry()}, **over)


# ---------- nextMilestone ----------


def test_next_milestone_good_is_based_on_the_current_streak() -> None:
    assert next_milestone(streak(4), TODAY) == NextMilestone(7, 3)
    assert next_milestone(make(), TODAY) == NextMilestone(1, 1)
    assert next_milestone(streak(7), TODAY) == NextMilestone(14, 7)


def test_next_milestone_bad_is_based_on_days_clean() -> None:
    assert next_milestone(clean(5), TODAY) == NextMilestone(7, 2)
    assert next_milestone(clean(29), TODAY) == NextMilestone(30, 1)


def test_next_milestone_is_none_past_the_last_level() -> None:
    assert next_milestone(clean(365), TODAY) is None
    assert next_milestone(clean(500), TODAY) is None


# ---------- awardMilestones ----------


def test_award_adds_every_reached_level_dated_today() -> None:
    h = award_milestones(clean(35), TODAY)
    assert list(h.milestones) == [1, 3, 7, 14, 30]
    assert all(d == TODAY for d in h.milestones.values())


def test_award_uses_the_given_day() -> None:
    day = date(2026, 1, 1)
    assert award_milestones(streak(3), day).milestones == {1: day, 3: day}


def test_award_is_sticky_when_history_is_edited() -> None:
    awarded = award_milestones(streak(8), TODAY)
    broken = replace(awarded, entries={})
    again = award_milestones(broken, TODAY)
    assert again.milestones == awarded.milestones
    assert again is broken


def test_award_is_idempotent_and_returns_the_same_object_when_nothing_is_new() -> None:
    once = award_milestones(streak(8), TODAY)
    twice = award_milestones(once, TODAY)
    assert twice is once
    none = make()
    assert award_milestones(none, TODAY) is none


def test_archived_habits_earn_no_new_milestones() -> None:
    archived = clean(35, archived=True)
    assert award_milestones(archived, TODAY) is archived


# ---------- bonus and scoring ----------


def test_bonus_is_points_times_level_over_2_per_earned_milestone() -> None:
    h = make(points=10, milestones={7: ago(1), 30: ago(1)})
    assert milestone_bonus(h) == (10 * 7) / 2 + (10 * 30) / 2


def test_bonus_adds_to_habit_score_and_total_score() -> None:
    plain = streak(3)
    earned = award_milestones(plain, TODAY)
    assert habit_score(plain, TODAY) == 30
    assert habit_score(earned, TODAY) == 30 + 5 + 15
    assert total_score([earned, plain], TODAY) == habit_score(earned, TODAY) + 30


def test_habits_without_milestones_keep_their_score() -> None:
    assert habit_score(clean(10), TODAY) == 390  # 39 clean days x 10


def test_bonus_rounds_halves_up() -> None:
    # 5 points x level 1 / 2 = 2.5 -> 3 (Python's round() would give 2).
    assert milestone_bonus(make(points=5, milestones={1: ago(1)})) == 3


# ---------- levels and extras ----------


def test_exports_the_nine_levels() -> None:
    assert MILESTONE_LEVELS == (1, 3, 7, 14, 30, 60, 90, 180, 365)


def test_new_awards_lists_levels_added_between_two_snapshots() -> None:
    before = [streak(2)]
    after = [award_milestones(before[0], TODAY)]
    assert new_awards(before, after) == [Award("h1", 1)]
    assert new_awards(after, after) == []
    assert new_awards([], after) == [Award("h1", 1)]


def test_milestone_labels_in_both_languages() -> None:
    daily = make()
    assert milestone_label(daily, 7) == "1 week"
    assert milestone_label(daily, 7, "sv") == "1 vecka"
    assert milestone_label(daily, 400) == "400 days"
    assert milestone_label(clean(1), 7) == "1 week"


def test_level_bonus_rounds_half_up():
    from custom_components.tracksince.logic.milestones import level_bonus

    assert level_bonus(10, 7) == 35
    assert level_bonus(1, 1) == 1  # 0.5 rounds up
    assert level_bonus(3, 3) == 5  # 4.5 rounds up


def test_milestone_message_good_and_bad_in_both_languages():
    from custom_components.tracksince.logic.milestones import milestone_message

    bad = Habit(id="b", kind="bad", name="Smoking", start=date(2026, 1, 1), points=4)
    good = Habit(id="g", kind="good", name="Stretch", start=date(2026, 1, 1), points=2)
    assert milestone_message(bad, 30, "en") == "🔥 Smoking: 30 days clean! +60 points"
    assert milestone_message(bad, 30, "sv") == "🔥 Smoking: 30 dagar utan återfall! +60 poäng"
    assert milestone_message(good, 7, "en") == "🍀 Stretch: 1 week streak! +7 points"
    assert milestone_message(good, 7, "sv") == "🍀 Stretch: 1 vecka i rad! +7 poäng"
    free = Habit(id="f", kind="good", name="X", start=date(2026, 1, 1), points=0)
    assert milestone_message(free, 7) == "🍀 X: 1 week streak!"


def test_non_daily_good_habits_count_times_not_days() -> None:
    from custom_components.tracksince.logic.milestones import milestone_message

    for schedule in (IntervalSchedule(7), WeekdaysSchedule((0,)), PerWeekSchedule(1)):
        h = make(name="Call", points=1, schedule=schedule)
        assert milestone_label(h, 1) == "1 time"
        assert milestone_label(h, 7) == "7 times"
        assert milestone_label(h, 1, "sv") == "1 gång"
        assert milestone_message(h, 7) == "🍀 Call: 7 times in a row! +4 points"
        assert milestone_message(h, 7, "sv") == "🍀 Call: 7 gånger i rad! +4 poäng"
