"""Short status texts (English and Swedish) used by sensors and notifications."""

from datetime import date
from typing import Literal

from .dates import add_days, weekday_index
from .models import Habit, PerWeekSchedule, WeekdaysSchedule
from .schedule import (
    days_since,
    done_days,
    effective_every,
    is_done,
    is_scheduled,
    is_skip,
    status,
    value_on,
    week_progress,
)

Lang = Literal["en", "sv"]

WEEKDAYS_SHORT: dict[Lang, tuple[str, ...]] = {
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    "sv": ("Mån", "Tis", "Ons", "Tors", "Fre", "Lör", "Sön"),
}


def plural(n: int, lang: Lang, one: str, many: str) -> str:
    """``"1 day"`` / ``"2 days"`` style counts."""
    return f"{n} {one if n == 1 else many}"


def _days(n: int, lang: Lang) -> str:
    return plural(n, lang, "day", "days") if lang == "en" else plural(n, lang, "dag", "dagar")


def _next_scheduled_name(h: Habit, today: date, lang: Lang) -> str:
    names = WEEKDAYS_SHORT[lang]
    for i in range(1, 8):
        d = add_days(today, i)
        if is_scheduled(h, d):
            return names[weekday_index(d)]
    return ""


def status_text(h: Habit, today: date, lang: Lang = "en") -> str:
    """Short status line, e.g. "Done today", "Overdue by 2 days", "Next: Fri"."""
    sv = lang == "sv"
    if h.kind == "bad":
        if status(h, today) == "slipped":
            return "Återfall idag" if sv else "Slipped today"
        return "Utan återfall" if sv else "Clean"
    if is_skip(h, today):
        return "Vilodag" if sv else "Rest day"
    st = status(h, today)
    if is_done(h, today):
        return "Klar idag" if sv else "Done today"
    partial = value_on(h, today)
    if h.target and partial > 0:
        left = h.target - partial
        if sv:
            return f"{left} {h.unit} kvar" if h.unit else f"{left} kvar"
        return f"{left} {h.unit or 'more'} to go"
    if isinstance(h.schedule, WeekdaysSchedule):
        if st == "overdue":
            return "Försenad" if sv else "Overdue"
        if st == "due":
            return "Ska göras idag" if sv else "Due today"
        name = _next_scheduled_name(h, today, lang)
        return f"Nästa: {name}" if sv else f"Next: {name}"
    if isinstance(h.schedule, PerWeekSchedule):
        need = week_progress(h, today).need
        if need <= 0:
            return "Veckan klar" if sv else "Week complete"
        if st == "overdue":
            return "Försenad" if sv else "Overdue"
        return f"{need} kvar den här veckan" if sv else f"{need} more this week"
    d = days_since(h, today)
    every = effective_every(h, today)
    started = len(done_days(h)) > 0
    if st == "overdue":
        if not started:
            return "Inte påbörjad" if sv else "Not started yet"
        late = _days(d - every, lang)
        return f"Försenad med {late}" if sv else f"Overdue by {late}"
    if st == "due":
        if not started:
            return "Inte påbörjad" if sv else "Not started yet"
        return "Ska göras idag" if sv else "Due today"
    if d == 0:
        return "Klar idag" if sv else "Done today"
    return f"Nästa om {_days(every - d, lang)}" if sv else f"Next in {_days(every - d, lang)}"


def progress_text(h: Habit, day: date) -> str:
    """e.g. "3/8 glasses" for a numeric habit on a day."""
    unit = f" {h.unit}" if h.unit else ""
    return f"{value_on(h, day)}/{h.target or 1}{unit}"
