# Rules

The habit rules, as implemented in `custom_components/tracksince/logic/` and checked by
`tests/logic/`. That package never imports Home Assistant and never reads the clock: "today" is
passed in. Weeks start on **Monday** (weekday 0). Halves round **up** (2.5 becomes 3).

A **good** habit is something you want to do, and its entries are the days you did it. A **bad**
habit is something you want to avoid, and its entries are the days you slipped.

## Done and rest days

- Normal good habit: done when the day has a non-skip entry with a value (default 1) above 0.
- Numeric habit (with a daily target): done when the amount reaches the target; a partial day is
  *not* done. A plain tick counts as the full target.
- A rest day (good habits only) never counts as done, never breaks a streak and earns 0 points. It
  makes the day `ok`, extends an interval goal by one day and counts toward a per-week quota. Adding
  an amount replaces it; subtracting from it does nothing.
- Days cannot be logged in the future, and bad habits not before their start date.

## Status

*Days since* counts from the last done day (good; rest days do not reset it) or the last slip
(bad), and from the start date when there is none.

| Habit | Status |
|---|---|
| Bad | `slipped` if there is an entry today, else `ok` |
| Good, done or rested today | `ok` |
| weekdays | `overdue` if the latest scheduled day before today (within 7 days, not before the start) was neither done nor rested; else `due` if today is scheduled; else `ok` |
| per week | `ok` when the week's quota is met; `overdue` when more are needed than there are days left, today included; else `due` |
| interval, never done | `due` while days since <= `every`, then `overdue` |
| interval, done before | with `e` = `every` + rest days since last done: `ok` below `e`, `due` at `e`, `overdue` above |

The *Today* list holds the good habits that are done, rested or partly logged today, or whose
status is not `ok` (never a weekdays habit on an unscheduled day), sorted overdue, due, ok, then by
manual order and name.

## Streaks

| Schedule | Chain continues while... | Current streak is alive while... |
|---|---|---|
| interval | the gap between done days, minus rest days in between, is <= `every` | days since <= `every` + rest days since last done |
| weekdays | no scheduled day between two done days was neither done nor rested; done days on other days still count | the same holds from the last done day to today |
| per week | a week succeeds when done + rest days >= times; consecutive successful weeks form the chain | the current week never breaks it |

The streak is the number of done days in the chain. A bad habit's best run is the longest gap
between slips (and the start date), the current one included. Its clean days are the days since the
start minus the slip days.

## Scoring

| Habit | Points |
|---|---|
| Good | `points` per done day |
| Numeric | per day: `points` x min(1, amount / target), so partial days count |
| Bad | `points` per clean day |

- Each earned milestone adds `points` x level / 2. The sum is rounded once, so a total can differ by
  a point from the sum of the events' `bonus` values.
- **Level** = score // 100 + 1.
- Archived habits keep their points (an archived bad habit keeps collecting them) but earn no new
  milestones and get no entities or reminders.
- Money and time saved are clean days x cost or minutes per day.

## Milestones

- **Levels**: 1, 3, 7, 14, 30, 60, 90, 180 and 365, measured against the current streak (good) or
  days clean (bad).
- Bad habits and good habits to do every day count days ("1 week"). Other good habits count how
  many times they were done ("7 times").
- **Sticky**: an earned milestone is never removed, even if the streak breaks or history is edited.
  It is dated the day it was awarded, not the day the run reached the level.
- Each is announced once, also when it was reached while Home Assistant was off. Several levels
  reached at once fire one event each, but only the highest gives a phone notification.

## Reminders

- Good habits: weekdays habits on scheduled days; interval habits every day from the due date until
  done; per-week habits every day until the week's quota is met.
- Bad habits: every day, as a supportive check-in.
- Nothing once today is done, rested or slipped, before the start date, or for archived habits.

Sending, buttons and snoozing are described in [reminders.md](reminders.md).
