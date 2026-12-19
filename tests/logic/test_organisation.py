"""Port of the relevant parts of habit-tracker src/__tests__/organisation.test.ts.

Not ported: the ``templates`` and ``palette and habitAccent`` blocks (UI-only: starter templates
and theme colours live in the app, not in the integration).
"""

from datetime import date

from factories import TODAY, make_habit

from custom_components.tracksince.logic.models import Entry, Habit
from custom_components.tracksince.logic.organisation import (
    active_habits,
    archived_habits,
    categories_of,
    move_habit,
    next_order,
    sort_by_order,
)
from custom_components.tracksince.logic.scoring import habit_score, sort_by_attention, total_score


def make(**over: object) -> Habit:
    fields: dict[str, object] = {"name": "Water", "start": date(2026, 9, 1)}
    fields.update(over)
    return make_habit(**fields)


def ids(habits: list[Habit]) -> list[str]:
    return [h.id for h in habits]


def order_of(habits: list[Habit]) -> dict[str, int]:
    return {h.id: h.order for h in habits}


def test_active_and_archived_habits_filter_without_mutating() -> None:
    a = make(id="a")
    b = make(id="b", archived=True)
    c = make(id="c", archived=False)
    given = [a, b, c]
    assert ids(active_habits(given)) == ["a", "c"]
    assert ids(archived_habits(given)) == ["b"]
    assert ids(given) == ["a", "b", "c"]


def test_by_order_sorts_by_order_then_name() -> None:
    hs = [
        make(id="1", name="Zed", order=0),
        make(id="2", name="Bee", order=1),
        make(id="3", name="Ant", order=1),
    ]
    assert ids(sort_by_order(hs)) == ["1", "3", "2"]


def test_categories_of_distinct_trimmed_case_insensitive_sorted() -> None:
    hs = [
        make(id="1", category="Health"),
        make(id="2", category=" health "),
        make(id="3", category="Home"),
        make(id="4"),
        make(id="5", category="  "),
    ]
    assert categories_of(hs) == ["Health", "Home"]


def _list() -> list[Habit]:
    return [
        make(id="a", name="A", order=0),
        make(id="b", name="B", order=1),
        make(id="c", name="C", order=2),
    ]


def test_move_habit_swaps_with_the_neighbour() -> None:
    assert order_of(move_habit(_list(), "b", "up")) == {"a": 1, "b": 0, "c": 2}
    assert order_of(move_habit(_list(), "b", "down")) == {"a": 0, "b": 2, "c": 1}


def test_move_habit_does_nothing_at_the_edges_but_keeps_orders_0_to_n_minus_1() -> None:
    assert order_of(move_habit(_list(), "a", "up")) == {"a": 0, "b": 1, "c": 2}
    assert order_of(move_habit(_list(), "c", "down")) == {"a": 0, "b": 1, "c": 2}
    assert order_of(move_habit(_list(), "nope", "up")) == {"a": 0, "b": 1, "c": 2}


def test_move_habit_normalises_gaps_and_duplicates_and_keeps_the_input_array_order() -> None:
    messy = [
        make(id="x", name="X", order=10),
        make(id="y", name="Y", order=10),
        make(id="z", name="Z", order=3),
    ]
    # Sorted: z(3), x(10), y(10). Moving y up swaps with x.
    moved = move_habit(messy, "y", "up")
    assert ids(moved) == ["x", "y", "z"]
    assert order_of(moved) == {"z": 0, "y": 1, "x": 2}


def test_move_habit_skips_archived_neighbours_and_leaves_their_position_alone() -> None:
    hs = [
        make(id="a", name="A", order=0),
        make(id="arch", name="Arch", order=1, archived=True),
        make(id="c", name="C", order=2),
    ]
    assert order_of(move_habit(hs, "c", "up")) == {"c": 0, "arch": 1, "a": 2}


def test_move_habit_does_not_mutate_its_input() -> None:
    given = _list()
    move_habit(given, "b", "up")
    assert order_of(given) == {"a": 0, "b": 1, "c": 2}


def test_sort_by_attention_uses_order_within_a_status_group() -> None:
    done = {TODAY: Entry()}
    ok_late = make(id="okLate", name="A", order=2, entries=done)
    ok_early = make(id="okEarly", name="Z", order=0, entries=done)
    overdue = make(id="overdue", name="M", order=5, start=date(2026, 9, 1))
    assert ids(sort_by_attention([ok_late, overdue, ok_early], TODAY)) == [
        "overdue",
        "okEarly",
        "okLate",
    ]


def test_sort_by_attention_is_stable_for_equal_order_and_name() -> None:
    a = make(id="a", entries={TODAY: Entry()})
    b = make(id="b", entries={TODAY: Entry()})
    assert ids(sort_by_attention([a, b], TODAY)) == ["a", "b"]
    assert ids(sort_by_attention([b, a], TODAY)) == ["b", "a"]


def test_archived_habits_still_count_toward_total_score() -> None:
    done = {TODAY: Entry()}
    kept = make(id="kept", archived=True, entries=done)
    live = make(id="live", entries=done)
    assert habit_score(kept, TODAY) > 0
    assert total_score([kept, live], TODAY) == habit_score(kept, TODAY) + habit_score(live, TODAY)
    assert total_score(active_habits([kept, live]), TODAY) == habit_score(live, TODAY)


def test_next_order_puts_new_habits_last() -> None:
    # Replaces the Jest "createHabit puts new habits last in the order".
    assert next_order([make(order=4), make(id="b", order=2)]) == 5
    assert next_order([]) == 0
