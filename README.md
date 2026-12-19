# TrackSince for Home Assistant

TrackSince tracks good and bad habits inside Home Assistant: days since, schedules, rest days,
numeric goals, streaks, points, milestones, reminders and history. One config entry per person,
one config subentry per habit. UI texts are available in English and Swedish.

## Status

**Phase 4 – actions and events.** Every habit is a device with sensors (days since, status, streak, best,
progress, points) and buttons (done, rest, +1, undo, slipped); every person has score and level
sensors, a **Today** to-do list and a **history calendar**. Habits can be logged from automations
and scripts with the `tracksince.*` **actions**, and every change fires a `tracksince_logged`
event. Milestone events and the dashboard come in the next phases. See
[docs/entities.md](docs/entities.md) and [docs/actions.md](docs/actions.md).

**Phase 5 – reminders.** Each habit's reminder times send an actionable notification to the
person's phones, with buttons that log the habit. See [docs/reminders.md](docs/reminders.md).

* **Phase 1 – pure logic.** The habit rules (schedules, rest days, streaks, scoring, milestones,
  stats, bad-habit tracking, reminder times, English/Swedish status texts) are pure Python in
  `custom_components/tracksince/logic/`, verified by pytest ports of the original app's Jest
  suites. See [docs/rules.md](docs/rules.md).
* **Phase 2 – integration core.** Config flow for a person, habit subentries (add and edit), a
  Store for the history, a runtime that joins them, and a midnight refresh. See
  [docs/architecture.md](docs/architecture.md).
* **Phase 3 – entities.** Habit sensors and buttons, person score and level, the Today to-do list
  and the history calendar, all in English and Swedish. See [docs/entities.md](docs/entities.md).
* **Phase 4 – actions and events.** `tracksince.log`, `rest`, `slip`, `undo`, `add_value` and
  `get_history`, plus the `tracksince_logged` event. See [docs/actions.md](docs/actions.md).
* **Phase 5 – reminders.** Actionable phone notifications at the reminder times, only while the
  habit is still due. See [docs/reminders.md](docs/reminders.md).
* **Phase 6 – milestones.** A `tracksince_milestone` event and an optional phone celebration for
  every new badge, plus *Next milestone in* and *Badges* sensors. See [Milestones](#milestones).

## Add a person and habits

1. Settings → Devices & services → Add integration → **TrackSince**. Enter the person's name.
   Optionally pick a Home Assistant `person` entity and the phones (Companion app devices) that
   should get this person's reminders. Add one entry per person in the household; the settings
   can be changed later under the entry's **Configure**.
2. On the TrackSince entry, choose **Add habit**:
   * **Good habit** (something you want to do): name, icon, points per day and an optional
     category, then the schedule (every N days, certain weekdays, or N times per week), an
     optional daily target with a unit (for example 8 glasses), and up to three reminder times.
   * **Bad habit** (something you want to stop): name, icon, points per clean day, and how many
     days you have already been clean; then an optional reason, cost and minutes lost per day,
     and a daily reminder time.
3. Use the habit's menu → **Edit habit** to change a habit later. The start date, streaks and
   history are kept. A habit can also be archived there; it keeps its points.

## Use it

* **Today list:** open **To-do** in the sidebar and choose the person's **Today** list. It shows the
  good habits that are due, overdue, done or rested today. Tick one to log it (a numeric habit
  gets its full target); untick to undo.
* **Buttons:** each habit has *Done*, *Rest day*, *Add one* (numeric) and *Undo today* buttons
  (bad habits: *Log slip* and *Undo today*). Put them on a dashboard, in an automation or press
  them from a notification.
* **History:** the person's **History** calendar shows done days (✓), rest days (💤) and slips (✕).
* Archived habits have no entities; their history stays in the calendar and in the score.

## Reminders on your phone

Reminders are sent to the phones you pick for the person: **Settings → Devices & services →
TrackSince → Configure** (or when adding the person) → *Phones to notify*. Choose the Companion
app device(s) of that person; several phones are fine. *Send reminders* turns all reminders of the
person off without removing the habits or phones.

At each reminder time of a habit, **if the habit is still due**, the phone gets a notification
with buttons:

* good habit: **Done**, **Rest**, **Snooze 1 h**
* numeric good habit: **+1**, **Done** (sets the whole target), **Snooze 1 h**
* bad habit: **Still clean ✓**, **Slipped**, **Snooze 1 h**

Logging the habit from anywhere (a button, the Today list, an action, a notification) removes its
notification again. Button texts and messages follow the Home Assistant language (English or
Swedish). If no phone can be found a warning is logged once. How it works, Android notes and
limits: [docs/reminders.md](docs/reminders.md).

## Actions and events

Every action targets a habit: choose the habit's **device** or any of its **entities**. Days
default to today and can never be in the future.

| Action | What it does | Fields |
|---|---|---|
| `tracksince.log` | Good habit done (a numeric habit gets its full target) | `day`, `value` |
| `tracksince.rest` | Good habit: rest day | `day` |
| `tracksince.slip` | Bad habit: log a slip | `day`, `trigger`, `note` |
| `tracksince.undo` | Remove whatever is logged on the day | `day` |
| `tracksince.add_value` | Numeric habit: add an amount (default 1) | `amount`, `day` |
| `tracksince.get_history` | Return days, status, streak and points (response data) | `start`, `end` |

```yaml
action: tracksince.log
target:
  entity_id: button.stretch_done   # or device_id: <the habit's device>
data:
  day: "2026-12-18"        # optional
```

Whenever a habit day changes, by a button, the to-do list or an action, TrackSince fires
**`tracksince_logged`** with `entry_id`, `person`, `habit_id`, `habit_name`, `kind`, `action`
(`done`, `rest`, `slip`, `undo` or `value`), `day` and, for numeric habits, `value`:

```yaml
triggers:
  - trigger: event
    event_type: tracksince_logged
    event_data:
      kind: bad
      action: slip
```

All fields, errors, response format and automation examples are in
[docs/actions.md](docs/actions.md).

Data is saved in `.storage/tracksince.<entry_id>` (history) and in the config entry (settings and
habit definitions); both are included in Home Assistant backups. Removing a person deletes their
history.

## Milestones

A habit earns a badge when its run reaches 1, 3, 7, 14, 30, 60, 90, 180 or 365 days: the current
streak for a good habit, the days clean for a bad one. Each badge adds bonus points
(points per day × level ÷ 2), which are part of the habit's *Points*, the person's *Total score*
and *Level*. Earned badges are kept for good, even if the streak breaks later.

* Every new badge fires the `tracksince_milestone` event once (see
  [docs/actions.md](docs/actions.md)); it does not fire again after a restart or when history is
  edited without reaching a new level.
* With phones chosen and reminders on, a plain notification celebrates the badge, for example
  "🏆 Smoking: 30 days clean! +60 points". Turn it off with **Celebrate milestones on my phone**
  under **Configure**.
* Each habit has the sensors *Next milestone in* (days left, empty after 1 year) and *Badges*
  (how many it has earned).

## Install (manual, private repo)

1. Install the "Samba share" add-on in Home Assistant, then run
   `scripts/Deploy-TrackSince.ps1` (optionally `-HaHost <name or IP>`; use `-WhatIf` to preview).
2. No Samba? Run `scripts/Deploy-TrackSince.ps1 -Zip`, upload `dist/tracksince-<version>.zip` with
   Studio Code Server or the File editor and extract it into `/config/custom_components/`.
3. Restart Home Assistant (Settings → System → Restart), then add the integration as described above.

Installing through the HACS Marketplace will be possible once the repository is public.

## Development

- Pure logic (`custom_components/tracksince/logic/`) is tested locally on Python 3.13:
  `python -m pip install -r requirements_dev_logic.txt`, then `python -m ruff check .` and
  `python -m pytest`.
- Home Assistant 2026.12 needs Python 3.14 and does not run on Windows, so `tests/ha/` runs in
  GitHub Actions only (they are skipped automatically when `homeassistant` is not installed).
- CI jobs: `logic`, `ha` (pytest-homeassistant 2026.12.2) and `hassfest`.

See [docs/development.md](docs/development.md) for details.

## Repository layout

```
custom_components/tracksince/   the integration (config flow, store, runtime, sensor/button/todo/calendar)
  logic/                        pure Python, never imports homeassistant (models, schedule, streaks, ...)
tests/logic/                    local pytest tests for the pure logic
tests/ha/                       pytest-homeassistant tests (CI only)
scripts/Deploy-TrackSince.ps1   deploy to the HA config share or build a zip
.github/workflows/ci.yml        CI
hacs.json                       HACS metadata
docs/rules.md                   the habit rules as implemented
docs/architecture.md            entries, subentries, store, runtime and entities
docs/entities.md                every entity: id example, meaning, when it exists
docs/actions.md                 the tracksince.* actions and the tracksince_logged event
```

## How this was built

TrackSince for Home Assistant was developed by Niclas Andersson with the help of AI coding
assistants (Anthropic's Claude), which wrote most of the code and documentation under his
direction. The habit rules are covered by automated tests, and the integration is tested in CI
against Home Assistant 2026.12.
