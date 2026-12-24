"""Long histories must stay fast: the logic runs in the Home Assistant event loop."""

from time import perf_counter

from factories import TODAY, make_habit

from custom_components.tracksince.logic.streaks import best_streak, current_streak


def test_streaks_of_a_long_history_are_fast() -> None:
    habit = make_habit(log=range(10_000))
    started = perf_counter()
    assert best_streak(habit, TODAY) == 10_000
    assert current_streak(habit, TODAY) == 10_000
    assert perf_counter() - started < 1
