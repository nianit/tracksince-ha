"""When reminders should fire and what they say.

The Home Assistant layer decides *when* to send; this module only says which days are due.
"""

from collections.abc import Callable, Iterable
from datetime import date, datetime, time
from typing import Literal, cast

from .dates import add_days, days_between, week_start
from .format import MONTHS_SHORT, WEEKDAYS_SHORT, progress_text
from .models import Habit, PerWeekSchedule, WeekdaysSchedule
from .schedule import (
    done_days,
    effective_every,
    is_done,
    is_scheduled,
    is_skip,
    slip_days,
    value_on,
    week_progress,
)

Lang = Literal["en", "sv"]

# How many days ahead reminder times are computed.
REMINDER_HORIZON_DAYS = 14
# Default cap for :func:`cap_times` (iOS keeps at most 64 pending local notifications).
MAX_SCHEDULED = 60


def time_text(t: time) -> str:
    """ "08:05" """
    return f"{t.hour:02d}:{t.minute:02d}"


def _good_due_on(h: Habit, day: date, today: date) -> bool:
    """Is a good habit expected on ``day`` (today or later, judged from the state today)?"""
    if day == today and (is_done(h, day) or is_skip(h, day)):
        return False
    if isinstance(h.schedule, WeekdaysSchedule):
        return is_scheduled(h, day)
    if isinstance(h.schedule, PerWeekSchedule):
        # Only the current week has progress; later weeks start fresh.
        if week_start(day) != week_start(today):
            return True
        return week_progress(h, today).need > 0
    done = done_days(h)
    if not done:
        return True  # never done: due from the start
    next_due = add_days(done[-1], effective_every(h, today))
    return days_between(next_due, day) >= 0


def _due_on(h: Habit, day: date, today: date) -> bool:
    """Should a reminder be sent on ``day``? Good: the habit is due; bad: not already slipped."""
    if day < h.start:
        return False
    if h.kind == "bad":
        return not (day == today and day in slip_days(h))
    return _good_due_on(h, day, today)


def is_due_now(h: Habit, now: datetime) -> bool:
    """Would a reminder still make sense right now (not archived, not logged today)?

    Used when a reminder fires or a snooze ends, to skip habits that were handled in between.
    """
    return not h.archived and _due_on(h, now.date(), now.date())


def reminder_times(
    h: Habit, now: datetime, horizon_days: int = REMINDER_HORIZON_DAYS
) -> list[datetime]:
    """Future moments (after ``now``, within ``horizon_days`` days including today) to remind.

    Sorted and deduplicated, in ``now``'s time zone. Archived habits and days before ``start``
    get none. Good habits: only days the habit is due; bad habits: every day, except today once
    slipped.
    """
    if h.archived or not h.reminders:
        return []
    today = now.date()
    seen: set[datetime] = set()
    out: list[datetime] = []
    for i in range(horizon_days):
        day = add_days(today, i)
        if not _due_on(h, day, today):
            continue
        for r in h.reminders:
            at = datetime.combine(day, r.replace(tzinfo=None), tzinfo=now.tzinfo)
            if at <= now or at in seen:
                continue
            seen.add(at)
            out.append(at)
    return sorted(out)


def next_reminder(h: Habit, now: datetime) -> datetime | None:
    """The next moment to remind about the habit, or None when nothing is coming up."""
    times = reminder_times(h, now)
    return times[0] if times else None


# ---------- Notification action ids ----------

ACTION_PREFIX = "TRACKSINCE"


def action_id(action: str, habit_id: str, day: date) -> str:
    """Id of a notification button: ``TRACKSINCE_<ACTION>_<habit id>_<yyyy-mm-dd>``."""
    return f"{ACTION_PREFIX}_{action}_{habit_id}_{day.isoformat()}"


def parse_action_id(value: object) -> tuple[str, str, date] | None:
    """``(action, habit id, day)`` of a TrackSince button id, or None for anything else.

    The habit id may itself contain underscores: the action is the second token and the day
    the last one.
    """
    if not isinstance(value, str):
        return None
    parts = value.split("_", 2)
    if len(parts) != 3 or parts[0] != ACTION_PREFIX or not parts[1]:
        return None
    habit_id, sep, day_text = parts[2].rpartition("_")
    if not sep or not habit_id:
        return None
    try:
        return parts[1], habit_id, date.fromisoformat(day_text)
    except ValueError:
        return None


def _days_word(n: int, lang: Lang) -> str:
    if lang == "sv":
        return f"{n} {'dag' if n == 1 else 'dagar'}"
    return f"{n} {'day' if n == 1 else 'days'}"


def notification_content(
    h: Habit, when: datetime, today: date, lang: Lang = "en"
) -> tuple[str, str]:
    """(title, body) of the notification for the reminder at ``when``.

    The title has no icon: habit icons are mdi names, not emoji.
    """
    if h.kind == "bad":
        last = max([h.start, *slip_days(h)])
        days = max(0, days_between(last, when.date()))
        if lang == "sv":
            title = f"{h.name}: {_days_word(days, lang)} utan återfall"
            fallback = "Inget återfall? Håll i! 💪"
        else:
            title = f"{h.name}: {_days_word(days, lang)} clean"
            fallback = "Still clean? Keep going 💪"
        return title, (h.reason or "").strip() or fallback
    day = when.date()
    partial = bool(h.target) and day == today and value_on(h, day) > 0
    if partial:
        suffix = "hittills — fortsätt!" if lang == "sv" else "so far — keep going"
        return h.name, f"{progress_text(h, day)} {suffix}"
    return h.name, "Ska göras idag" if lang == "sv" else "Due today"


def cap_times[T](
    items: Iterable[T],
    max_items: int = MAX_SCHEDULED,
    *,
    key: Callable[[T], datetime] | None = None,
) -> list[T]:
    """Keep the earliest ``max_items`` items (sorted by ``key``; the item itself by default)."""
    getter = key or cast("Callable[[T], datetime]", lambda item: item)
    return sorted(items, key=getter)[:max_items]


def next_reminder_text(h: Habit, now: datetime, lang: Lang = "en") -> str | None:
    """ "Today 18:00", "Tomorrow 07:30", "Fri 9 Oct 18:00", or None when nothing is coming up."""
    times = reminder_times(h, now)
    if not times:
        return None
    nxt = times[0]
    diff = days_between(now.date(), nxt.date())
    if diff == 0:
        when = "Idag" if lang == "sv" else "Today"
    elif diff == 1:
        when = "Imorgon" if lang == "sv" else "Tomorrow"
    else:
        weekday = WEEKDAYS_SHORT[lang][nxt.weekday()]
        when = f"{weekday} {nxt.day} {MONTHS_SHORT[lang][nxt.month - 1]}"
    return f"{when} {time_text(nxt.time())}"
