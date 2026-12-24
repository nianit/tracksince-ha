"""Milestone badges: streak (good) or clean-run (bad) levels that earn a badge and bonus points."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from typing import Literal

from ._util import round_half_up
from .models import Habit
from .schedule import days_since
from .streaks import current_streak

Lang = Literal["en", "sv"]

MILESTONE_LEVELS: tuple[int, ...] = (1, 3, 7, 14, 30, 60, 90, 180, 365)

MILESTONE_LABELS: dict[Lang, dict[int, str]] = {
    "en": {
        1: "1 day",
        3: "3 days",
        7: "1 week",
        14: "2 weeks",
        30: "30 days",
        60: "60 days",
        90: "90 days",
        180: "6 months",
        365: "1 year",
    },
    "sv": {
        1: "1 dag",
        3: "3 dagar",
        7: "1 vecka",
        14: "2 veckor",
        30: "30 dagar",
        60: "60 dagar",
        90: "90 dagar",
        180: "6 månader",
        365: "1 år",
    },
}

MILESTONE_EMOJI: dict[int, str] = {
    1: "🌱",
    3: "🌿",
    7: "🍀",
    14: "⭐",
    30: "🔥",
    60: "💪",
    90: "🏅",
    180: "🏆",
    365: "👑",
}


def milestone_label(level: int, lang: Lang = "en") -> str:
    labels = MILESTONE_LABELS[lang]
    if level in labels:
        return labels[level]
    return f"{level} days" if lang == "en" else f"{level} dagar"


def milestone_emoji(level: int) -> str:
    return MILESTONE_EMOJI.get(level, "🎖️")


def current_run(h: Habit, today: date) -> int:
    """The run milestones are measured against: current streak (good) or days clean (bad)."""
    return current_streak(h, today) if h.kind == "good" else days_since(h, today)


@dataclass(frozen=True, slots=True)
class NextMilestone:
    level: int
    in_days: int


def next_milestone(h: Habit, today: date) -> NextMilestone | None:
    """The next level above the current run and the days still needed; None past the last level."""
    run = current_run(h, today)
    level = next((lv for lv in MILESTONE_LEVELS if lv > run), None)
    return None if level is None else NextMilestone(level=level, in_days=level - run)


def award_milestones(h: Habit, today: date) -> Habit:
    """Add every level <= the current run that is not yet earned, dated ``today``.

    Earned milestones are never removed. Archived habits earn no new ones. Returns the *same
    object* when nothing is new.
    """
    if h.archived:
        return h
    run = current_run(h, today)
    fresh = [lv for lv in MILESTONE_LEVELS if lv <= run and lv not in h.milestones]
    if not fresh:
        return h
    milestones = dict(h.milestones)
    for lv in fresh:
        milestones[lv] = today
    return replace(h, milestones=milestones)


def level_bonus(points: int, level: int) -> int:
    """Bonus points of one milestone: points x level / 2, rounded half up."""
    return round_half_up(points * level / 2)


def milestone_message(h: Habit, level: int, lang: Lang = "en") -> str:
    """Celebration text, e.g. "🏆 Smoking: 30 days clean! +60 points" (no points part if 0)."""
    label = milestone_label(level, lang)
    bonus = level_bonus(h.points, level)
    if lang == "sv":
        what = f"{label} utan återfall" if h.kind == "bad" else f"{label} i rad"
        extra = f" +{bonus} poäng" if bonus > 0 else ""
    else:
        what = f"{label} clean" if h.kind == "bad" else f"{label} streak"
        extra = f" +{bonus} points" if bonus > 0 else ""
    return f"{milestone_emoji(level)} {h.name}: {what}!{extra}"


def milestone_bonus(h: Habit) -> int:
    """Bonus points: points x level / 2 for each earned milestone."""
    return round_half_up(sum(h.points * level / 2 for level in h.milestones))


@dataclass(frozen=True, slots=True)
class Badge:
    habit: Habit
    level: int
    day: date


def recent_badges(habits: Iterable[Habit], limit: int = 5) -> list[Badge]:
    """The most recently earned badges across habits, newest first (ties: higher level first)."""
    all_badges = [Badge(h, level, day) for h in habits for level, day in h.milestones.items()]
    all_badges.sort(key=lambda b: (b.day, b.level), reverse=True)
    return all_badges[:limit]


@dataclass(frozen=True, slots=True)
class Award:
    habit_id: str
    level: int


def new_awards(before: Iterable[Habit], after: Iterable[Habit]) -> list[Award]:
    """Levels in ``after`` that are not in ``before`` for the same habit, ascending per habit."""
    prev = {h.id: h for h in before}
    out: list[Award] = []
    for h in after:
        old = prev.get(h.id)
        if old is h:
            continue
        out.extend(
            Award(h.id, level)
            for level in sorted(h.milestones)
            if old is None or level not in old.milestones
        )
    return out
