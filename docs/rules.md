# Rules

The habit rules, as implemented in `custom_components/tracksince/logic/` (pure Python, no Home
Assistant imports). They are a port of the TrackSince app's TypeScript logic and are checked by
the pytest suites in `tests/logic/`, which reuse the app's Jest cases with the same inputs and
expected numbers.

Conventions:

- Days are `datetime.date` values. "Today" is the date passed in as `today` (Home Assistant's local
  date); logic functions never read the clock. Functions that stamp a time take `now: datetime`.
- Weeks start on **Monday**. Weekday index: 0 = Monday ... 6 = Sunday.
- Habits are immutable. Mutations (`toggle_day`, `set_value`, `add_value`, `toggle_skip`,
  `cycle_day`, `log_slip`, `award_milestones`) return a **new** `Habit`;
  `add_value`/`award_milestones` return the *same* object when nothing changes.
- JavaScript-style rounding is used where points are rounded: halves round **up**
  (`round_half_up`), so 2.5 becomes 3 (Python's `round` would give 2).

## Data model

`Habit` (`models.py`): `id`, `kind` (`good` or `bad`), `name`, `icon` (an `mdi:` name), `points`,
`start`, `schedule`, `entries` (`dict[date, Entry]`), `target`, `unit`, `archived`, `order`,
`reason`, `cost_per_day`, `minutes_per_day`, `reminders` (`list[time]`), `milestones`
(`dict[level, date earned]`).

`Entry`: `value`, `skip`, `note`, `trigger`, `at` (a `datetime`).

- **good**: something you want to do; `entries` holds the days you did it.
- **bad**: something you want to avoid; `entries` holds the days you slipped.

Schedules: `IntervalSchedule(every)`, `WeekdaysSchedule(days)`, `PerWeekSchedule(times)`.

Storage split: the definition (everything except `entries` and `milestones`) is stored as config
subentry data via `definition_to_dict` / `habit_from_dicts`; the history is stored via
`history_to_dict` / `history_from_dict`. Both are JSON-compatible (dates as ISO strings, reminders
as `"HH:MM"`, schedule as `{"type": "interval" | "weekdays" | "per_week", ...}`).

## Rest days

A rest day is an entry with `skip=True` on a good habit.

- Never counts as done, never breaks a streak, earns **0** points.
- Makes today's status `ok`.
- Extends an interval goal by one day each (see Status).
- On a per-week habit it counts toward the week's quota.
- Set with `toggle_skip`, or by `cycle_day`, which cycles a good habit: *not done -> done -> rest
  -> not done*. Adding to a numeric habit (`add_value`) replaces a rest day; subtracting from a
  rest day does nothing.
- Bad habits have no rest days.

## Done day

- Normal good habit: a non-skip entry whose `value` (default 1) is > 0.
- Numeric habit (good, `target > 0`): `value >= target`. An entry without a value counts as the
  full target. A partial day is *not* done.

`value_on` is the amount logged on a day (0 for a rest day or no entry; a plain tick is 1, or the
full target for a numeric habit). `ratio_on` is the fraction of the target reached, capped at 1.

## Logging

- `toggle_day(h, day, now)`: removes the entry if there is one, otherwise adds a plain one. `at` is
  stamped with `now` only when `day == now.date()`.
- `set_value(h, day, value, now)`: rounds the amount (half up), clamps it at 0. Reaching 0 removes
  the entry unless it has a note or trigger. Replaces a rest day. Stamps `at` when the day is today.
- `add_value(h, day, delta, now)`: `set_value(value_on + delta)`.
- `can_log(h, day, today)`: not in the future; bad habits only from `start`.

## Days since

`days_since` = days from the later of `start` and the last logged day to today.

- Good: last done day (rest days do not reset it).
- Bad: last slip.

## Status

`status(h, today)` returns `ok`, `due`, `overdue` or `slipped`.

| Habit | Result |
|---|---|
| Bad | `slipped` if an entry exists today, else `ok` |
| Good, done or rested today | `ok` |
| weekdays | `overdue` if the most recent scheduled day before today (looking back up to 7 days, on/after `start`) was neither done nor rested; else `due` if today is scheduled; else `ok` |
| per week | `ok` when the week's quota is met; `overdue` when the number still needed is more than the days left in the week (including today); else `due` |
| interval, never done | `due` while `days_since <= every`, then `overdue` |
| interval, done before | with `e = every + rest days since last done`: `ok` if `days_since < e`, `due` if `== e`, `overdue` if `> e` |

`is_on_today`: good habits that are done, rested or have a value today, or whose status is not `ok`
(a weekdays habit on an unscheduled day is excluded). `sort_by_attention` orders habits overdue,
slipped, due, ok, using the manual order (then name) within a status.

## Streaks (good habits)

| Schedule | Chain continues while... | Current streak is alive while... |
|---|---|---|
| interval | the gap between consecutive done days, minus rest days in between, is <= `every` | `days_since <= every + rest days since last done` |
| weekdays | no scheduled day (on/after `start`) between two done days was neither done nor rested; done days on unscheduled days still count | no such missed scheduled day between the last done day and today |
| per week | a week is successful when `done + rest days >= times`; the streak is the done days across consecutive successful weeks | the current week never breaks it; its done days are added to the preceding successful weeks |

- The streak value is the number of done days in the chain.
- `current_streak` is 0 once the chain is dead; `best_streak` keeps the longest chain.
- Numeric habits: only full-target days count.

### Bad habits

- `best_run`: longest gap between marks (`start` and every slip), or the current run if that is longer.
- `clean_days`: days from `start` to today minus slip days on/after `start`, never below 0.

## Live counter and savings (bad habits)

- `last_slip_at(h, tz=None)`: the latest slip's `at`. A slip without `at` (past days) counts from
  midnight at the start of the *next* day. With no slips, midnight at the start of `start`. A slip
  never moves it before `start`.
- `clean_duration(h, now)`: whole days, hours and minutes since `last_slip_at` (in `now`'s time
  zone), never negative. `format_duration` renders "12 d 4 h 37 min" (leading zero units dropped).
- `savings(h, today)`: `clean_days x cost_per_day` and `clean_days x minutes_per_day` (unset is 0).
  `savings_text` gives "Saved 420 kr · 14 h" ("Sparat ..." in Swedish) or an empty string; money
  has no decimals; time shows as "45 min", "14 h 20 min" or "3 d 2 h".
- `log_slip(h, day, now, trigger, note)`: creates the slip entry. `at` only when `day` is today;
  trigger and note are trimmed and omitted when empty. Replaces any entry for that day.

## Scoring

| Habit | Points |
|---|---|
| Good | `points` per done day |
| Numeric | per non-rest entry: `round_half_up(points * min(1, value / target))`. Partial days count; going over target adds nothing |
| Bad | `points` per clean day (`clean_days`) |
| Rest day | 0 |

- Earned milestones add a bonus: `habit_score` = day points + `milestone_bonus`.
- `total_score` = sum over all habits.
- **Level** = `score // 100 + 1`; progress = `(score % 100) / 100`; points to next = `100 - score % 100`.
- **Archived habits keep their earned points**: `total_score` is summed over whatever habits you pass
  it, so pass all of them. An archived bad habit's clean days therefore keep counting towards its
  points. An archived habit earns no new milestones and gets no entities or reminders.

## Milestones

- **Levels**: 1, 3, 7, 14, 30, 60, 90, 180, 365 days, with labels (English and Swedish) and an
  emoji per level (🌱 🌿 🍀 ⭐ 🔥 💪 🏅 🏆 👑).
- **Current run** (`current_run`): `current_streak` for good habits, `days_since` (days clean) for
  bad habits.
- **Next milestone** (`next_milestone`): the first level above the current run and the days still
  needed; `None` past 365.
- **Awarding** (`award_milestones(h, today)`): adds every level <= the current run that is not yet in
  `milestones`, with today's date as the value. Returns the same object when nothing is new.
- **Sticky**: earned milestones are never removed, even if the streak breaks or history is edited.
  The date is the day it was awarded, not the day the run reached the level.
- **Bonus** (`milestone_bonus`): `round_half_up(sum over earned levels of points x level / 2)`.
- `recent_badges` lists the latest earned badges newest first (ties: higher level first);
  `new_awards(before, after)` returns the levels that appeared between two snapshots, which the
  integration uses to fire `tracksince_milestone`.
- `level_bonus(points, level)` is the bonus of one badge (`round_half_up(points x level / 2)`, the
  event's `bonus`). `milestone_bonus` rounds the *sum*, so a habit's total can differ by one point
  from the sum of its events' bonuses when the points are odd.
- `milestone_message(h, level, lang)` is the celebration text, for example
  "🏆 Smoking: 30 days clean! +60 points" / "30 dagar utan återfall! +60 poäng"; good habits say "streak" /
  "i rad", and the points part is left out when the bonus is 0.
- **Events**: the integration fires `tracksince_milestone` for each award, once. Awards found while
  loading (a new habit with days already clean, a run that passed a level while Home Assistant was
  off) fire after startup and are saved, so they do not fire again. Phone notifications for several
  levels at once share a tag, so the phone shows the highest.
- The app's "legacy milestones" (levels reached before badges existed) are not ported: this is a
  fresh start with no imported data.

## Statistics

**Completion rate** (`completion_rate(h, today, days=30)`, 0..1) looks at the last `days` days
ending today. Days before `start` and rest days are not counted. It is 0 when nothing is eligible.

| Habit | Rate |
|---|---|
| Bad | clean days / eligible days |
| weekdays | done / scheduled days |
| interval | days "on track" / eligible days; a day is on track when a done day falls within the last `every` days, that day included |
| per week | average over the weeks overlapping the window of `min(1, done / (times - rest days))`; weeks with no quota left are skipped; the current week counts only once its quota is met |

**Run history** (`run_history`): good habits list the streak chains using the same rules as
`current_streak`/`best_streak` (`streak_runs`), with the first and last done day and the number of
done days. Bad habits list clean runs: a run starts on `start` or on a slip day and ends the day
before the next slip; the current run ends today. Lengths are the same as in `best_run`;
zero-length runs are left out.

**Heatmap** (`year_cells`): 53 Monday-first weeks ending with this week (or with the week
containing 31 Dec of a given year). Cell kinds: `done`, `partial` (numeric, level 1-3 by progress),
`skip`, `slip`, `clean` (bad habit, after start), `none`, `future`.

**Totals** (`totals`): done days (good) or clean days (bad), slips, rest days, summed amounts (a
plain tick counts 1) and points (`habit_score`).

## Reminders

`reminder_times(h, now, horizon_days=14)` returns the future moments (strictly after `now`, today
included, sorted, no duplicates, in `now`'s time zone) at which the habit's reminder times should
fire. Archived habits, habits without reminders and days before `start` get nothing.

- Good, weekdays: scheduled weekdays only.
- Good, interval: every day from the next due date on, where next due = last done day +
  `effective_every` (the interval plus rest days taken since). Never done: every day. Overdue habits
  keep being reminded until done.
- Good, per week: every day of the current week while the quota (`done + rest days`) is not met;
  none for the rest of the week once it is; every day of later weeks.
- Today is left out when the habit is already done or rested today.
- Bad: every day (a supportive check-in), except today once a slip is logged.

`notification_content(h, when, today, lang)` returns `(title, body)`: good "name" with "Due today"
(or "3/8 glasses so far — keep going" when a numeric habit has progress today); bad "name: N days
clean" with the reason when set, otherwise "Still clean? Keep going 💪". Titles carry no icon
because habit icons are `mdi:` names. `cap_times` keeps the earliest 60 items; `next_reminder_text`
gives "Today 18:00", "Tomorrow 07:30" or "Fri 9 Oct 18:00".

`is_due_now(h, now)` says whether a reminder would still make sense right now (used when a timer
fires or a snooze ends). `next_reminder(h, now)` is the first upcoming moment. `action_id` /
`parse_action_id` build and read the notification button ids
`TRACKSINCE_<ACTION>_<habit id>_<yyyy-mm-dd>`.

Whether and how a reminder is actually sent (to which phone, with which buttons) is the Home
Assistant layer's job: see [reminders.md](reminders.md).

## Organisation

- `sort_by_order`: manual `order` ascending, then name (case-insensitive); stable.
- `move_habit(habits, id, "up" | "down")`: swaps a habit with its visible (non-archived) neighbour
  and renumbers every `order` to 0..n-1. At an edge or for an unknown id nothing moves but the
  orders are still normalised. Returns habits in the input order.
- `active_habits`, `archived_habits`, `next_order` (place a new habit last).

## Texts

`format.py` has the short texts used by sensors and notifications, with a `lang` of `"en"` or
`"sv"`: `status_text` ("Done today", "Rest day", "Due today", "Next: Wed", "Overdue", "3 more this
week", "Week complete", "Overdue by 2 days", "Next in 1 day", "Not started yet", "Clean", "Slipped
today", "5 glasses to go"), `goal_text` ("every 3 days", "Mon, Wed, Fri", "3× per week"),
`progress_text`, `format_duration`, `format_minutes`, `format_money` and `savings_text`.
