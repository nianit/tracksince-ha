# Entities

Everything is created per person (config entry) and per habit (config subentry). Names come from the
translations (English and Swedish); the entity ids below are examples for a person named *Niclas*
and a habit named *Stretch* (Home Assistant derives the ids from the device name and the entity
name, so they follow the habit's name in the language you use).

A **habit** is a device named after the habit. The **person** is a device named after the person.
Unique ids are `<subentry_id>_<key>` for habits and `<entry_id>_<key>` for the person.

Archived habits have **no** entities (their device is removed when the entry reloads; archive again
or un-archive in *Edit habit* to remove or bring them back). Their points still count in the
person's score and their history stays in the calendar. An archived habit earns no new
badges, but an archived bad habit's clean days keep counting towards its points.

## Habit sensors

| Key | Example entity id | Meaning | Exists |
|---|---|---|---|
| `days_since` | `sensor.stretch_days_since` | Days since the habit was last done (good; rest days do not reset it) or since the last slip (bad); counted from the start date when there is none. Unit `d`. Uses the habit's own icon. | every habit |
| `status` | `sensor.stretch_status` | Enum: `ok`, `due`, `overdue`, `slipped` (bad habit slipped today) or `rest` (good habit rested today). Attribute `description` is a short text such as "Due today" in the Home Assistant language. | every habit |
| `current_streak` | `sensor.stretch_current_streak` | Current streak (consecutive goal intervals, scheduled days or weeks, depending on the schedule). | good habits |
| `best_streak` | `sensor.stretch_best_streak` | Longest streak so far. | good habits |
| `clean_run` | `sensor.sugar_clean_run` | Current clean run in days (since the last slip). Unit `d`. | bad habits |
| `best_run` | `sensor.sugar_best_run` | Longest clean run so far, including the current one. Unit `d`. | bad habits |
| `money_saved` | `sensor.sugar_money_saved` | Clean days × cost per day, in Home Assistant's currency. | bad habits with a cost per day |
| `time_saved` | `sensor.sugar_time_saved` | Clean days × minutes per day, shown in hours. | bad habits with minutes per day |
| `today_progress` | `sensor.water_today_progress` | Amount logged today, in the habit's unit (for example `glasses`). | good habits with a daily target |
| `points` | `sensor.stretch_points` | The habit's score: points per done (good) or clean (bad) day plus milestone bonuses. | every habit |
| `next_milestone` | `sensor.stretch_next_milestone` | Days until the next milestone level (1, 3, 7, 14, 30, 60, 90, 180, 365), or times left for a good habit that is not to be done every day; unknown once the current run is at 365 or more. Unit `d`, or `times` (`gånger` in Swedish). | every habit |
| `badges` | `sensor.stretch_badges` | How many milestone badges the habit has earned. | every habit |

## Habit buttons

Buttons log for **today** (Home Assistant's local day). Pressing is safe to repeat: *Done* and
*Rest day* do nothing when today is already in that state, and a repeated *Log slip* keeps the
first slip's trigger and note. Undoing is a separate button.

| Key | Example entity id | Does | Exists |
|---|---|---|---|
| `done` | `button.stretch_done` | Marks today done (a numeric habit gets its full target; replaces a rest day). | good habits |
| `rest` | `button.stretch_rest` | Marks today as a rest day (replaces a done entry). Rest days do not break a streak or reset days since. | good habits |
| `plus_one` | `button.water_plus_one` | Adds 1 to today's amount. | good habits with a daily target |
| `undo_today` | `button.stretch_undo_today` | Removes whatever is logged today (done, amount, rest day or slip). | every habit |
| `slipped` | `button.sugar_slipped` | Logs a slip today; days since and the clean run restart at 0. | bad habits |

## Person entities

| Key | Example entity id | Meaning |
|---|---|---|
| `total_score` | `sensor.niclas_total_score` | Sum of all habit scores, archived habits included. |
| `level` | `sensor.niclas_level` | Level = score ÷ 100 + 1. |
| `today` (to-do) | `todo.niclas_today` | Today's checklist: the person's non-archived good habits that are due, overdue, done or rested today, most urgent first. The state is the number of unchecked items. Item uid = the habit's subentry id; a numeric habit shows its progress ("Water (3/8 glasses)"). Ticking logs today (numeric: the full target), unticking puts back what was logged before (such as 3 of 8 glasses; forgotten after a restart) or removes today's entry; a rest day shows as ticked. Items cannot be added, renamed or removed here. Works with `todo.update_item` and `todo.get_items`. |
| `history` (calendar) | `calendar.niclas_history` | History as all-day events: `✓ <habit>` done days (numeric habits only when the target was reached, description "8/8 glasses"), `💤 <habit>` rest days and `✕ <habit>` slips (description: trigger and note). Includes archived habits. The calendar has no "next event", so its state is always `off`; use `calendar.get_events` or the calendar view. |

All entities refresh when something is logged (by any route) and at midnight, so statuses, days
since and the to-do list move on to the new day without polling.
