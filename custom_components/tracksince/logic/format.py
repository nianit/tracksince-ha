"""Short status and goal texts (English and Swedish) used by sensors and notifications."""

from datetime import date
from typing import Literal

from ._util import round_half_up
from .badhabits import Duration, savings
from .dates import add_days, weekday_index
from .models import Habit, IntervalSchedule, PerWeekSchedule, Schedule, WeekdaysSchedule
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

MONTHS_SHORT: dict[Lang, tuple[str, ...]] = {
    "en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
    "sv": ("jan", "feb", "mar", "apr", "maj", "jun", "jul", "aug", "sep", "okt", "nov", "dec"),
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


def _sv_ordinal(n: int) -> str:
    return f"{n}:{'a' if n % 10 in (1, 2) and n % 100 not in (11, 12) else 'e'}"


def goal_text(s: Schedule, lang: Lang = "en") -> str:
    """The goal of a schedule, e.g. "every 3 days", "Mon, Wed, Fri", "3× per week"."""
    sv = lang == "sv"
    if isinstance(s, IntervalSchedule):
        if s.every == 1:
            return "varje dag" if sv else "every day"
        if s.every == 7:
            return "varje vecka" if sv else "weekly"
        return f"var {_sv_ordinal(s.every)} dag" if sv else f"every {s.every} days"
    if isinstance(s, WeekdaysSchedule):
        if len(s.days) == 7:
            return "varje dag" if sv else "every day"
        names = WEEKDAYS_SHORT[lang]
        return ", ".join(names[i] for i in sorted(s.days))
    return f"{s.times}× per vecka" if sv else f"{s.times}× per week"


# ---------- Durations, money and savings ----------


def format_duration(d: Duration) -> str:
    """ "12 d 4 h 37 min"; leading zero units are dropped ("4 h 37 min", "37 min")."""
    if d.days > 0:
        return f"{d.days} d {d.hours} h {d.minutes} min"
    if d.hours > 0:
        return f"{d.hours} h {d.minutes} min"
    return f"{d.minutes} min"


def format_minutes(total: float) -> str:
    """A total number of minutes as "45 min", "14 h 20 min" or "3 d 2 h"."""
    t = max(0, round_half_up(total))
    days, hours, minutes = t // 1440, (t % 1440) // 60, t % 60
    if days > 0:
        return f"{days} d {hours} h"
    if hours > 0:
        return f"{hours} h {minutes} min" if minutes else f"{hours} h"
    return f"{minutes} min"


def format_money(amount: float, currency: str) -> str:
    """Whole amount with the currency, e.g. "420 kr"."""
    return f"{round_half_up(amount)} {currency}".strip()


def savings_text(h: Habit, currency: str, today: date, lang: Lang = "en") -> str:
    """ "Saved 420 kr · 14 h" ("Sparat ..." in Swedish), or '' when no cost or time is set."""
    s = savings(h, today)
    parts: list[str] = []
    if h.cost_per_day:
        parts.append(format_money(s.money, currency))
    if h.minutes_per_day:
        parts.append(format_minutes(s.minutes))
    if not parts:
        return ""
    return f"{'Sparat' if lang == 'sv' else 'Saved'} {' · '.join(parts)}"
