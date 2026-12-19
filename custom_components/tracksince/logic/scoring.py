"""Points, levels and attention ordering.

Good habits earn their points for every day done; bad habits for every clean day. Earned milestones
add a bonus. Archived habits keep their earned points.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from ._util import round_half_up
from .dates import add_days
from .milestones import milestone_bonus
from .models import Habit
from .organisation import order_key
from .schedule import Status, done_days, is_logged, is_numeric, is_skip, ratio_on, status
from .streaks import clean_days

_ATTENTION: dict[Status, int] = {"overdue": 0, "slipped": 1, "due": 2, "ok": 3}

POINTS_PER_LEVEL = 100


def sort_by_attention(habits: Iterable[Habit], today: date) -> list[Habit]:
    """Things that need attention first; within a status group manual order (then name) applies."""
    return sorted(habits, key=lambda h: (_ATTENTION[status(h, today)], *order_key(h)))


def day_points(h: Habit, day: date) -> int:
    """Points for one logged good day: full points, or a share of them for a partial numeric day."""
    return round_half_up(h.points * ratio_on(h, day))


def _base_points(h: Habit, today: date) -> int:
    if h.kind == "bad":
        return clean_days(h, today) * h.points
    if not is_numeric(h):
        return len(done_days(h)) * h.points
    return sum(0 if is_skip(h, d) else day_points(h, d) for d in h.entries)


def habit_score(h: Habit, today: date) -> int:
    """Day points plus the bonus for earned milestones."""
    return _base_points(h, today) + milestone_bonus(h)


def total_score(habits: Iterable[Habit], today: date) -> int:
    """Includes archived habits: earned points are kept."""
    return sum(habit_score(h, today) for h in habits)


@dataclass(frozen=True, slots=True)
class LevelInfo:
    level: int
    progress: float
    to_next: int


def level_info(score: int) -> LevelInfo:
    return LevelInfo(
        level=score // POINTS_PER_LEVEL + 1,
        progress=(score % POINTS_PER_LEVEL) / POINTS_PER_LEVEL,
        to_next=POINTS_PER_LEVEL - (score % POINTS_PER_LEVEL),
    )


@dataclass(frozen=True, slots=True)
class DaySummary:
    day: date
    done: int
    slips: int


def last_seven_days(habits: Iterable[Habit], today: date) -> list[DaySummary]:
    """Good habits done and bad habits slipped per day for the last 7 days (oldest first)."""
    habits = list(habits)
    out: list[DaySummary] = []
    for idx in range(7):
        day = add_days(today, idx - 6)
        hits = [h for h in habits if is_logged(h, day)]
        out.append(
            DaySummary(
                day=day,
                done=sum(1 for h in hits if h.kind == "good"),
                slips=sum(1 for h in hits if h.kind == "bad"),
            )
        )
    return out
