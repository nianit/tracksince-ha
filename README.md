# TrackSince for Home Assistant

TrackSince tracks good and bad habits inside Home Assistant: days since, schedules, rest days,
numeric goals (for example 8 glasses of water), streaks, points and levels, milestone badges,
phone reminders with action buttons, and a history calendar. One config entry per person, one
config subentry per habit. English and Swedish.

**Status: version 0.2.0**, feature-complete and ready for a first test on a real Home Assistant.
Not yet run on a live instance; it is tested with automated tests and in CI against Home Assistant
2026.12. It is installed by hand for now (see below); HACS comes when the repository is public.

## What you get

* **Per habit** (a device): sensors for days since, status, streak, best, today's progress,
  points, next milestone and badges, money and time saved (bad habits), and buttons for Done, Rest day, +1, Undo and Slipped.
* **Per person:** total score, level, a **Today** to-do list and a **History** calendar.
* **Actions and events** for automations: `tracksince.log`, `rest`, `slip`, `undo`, `add_value`,
  `get_history`, and the events `tracksince_logged` and `tracksince_milestone`.
* **Reminders** as actionable notifications on the person's phones, only while a habit is still
  due, plus a celebration for every new badge.

## Install

Manual install from this repository: the **Samba share** add-on plus
`scripts/Deploy-TrackSince.ps1`, or a zip with `-Zip`. Then restart Home Assistant and add the
integration. Step by step, with troubleshooting: **[docs/install.md](docs/install.md)**.

## First setup

1. Settings → Devices & services → Add integration → **TrackSince**. Enter the person's name;
   optionally pick the phones (Companion app devices) for reminders. One entry per person.
2. On the entry choose **Add habit**:
   * **Good habit:** name, icon, points per day, the schedule (every N days,
     certain weekdays, or N times per week), an optional daily target with a unit, up to three
     reminder times.
   * **Bad habit:** name, icon, points per clean day, days already clean; optionally a reason,
     cost and minutes lost per day, and a daily reminder time.
3. Change a habit later from its menu → **Edit habit** (start date, streaks and history are
   kept); archive it there to hide it while keeping its points (an archived bad habit's clean days
   keep adding points).
4. Phones, *Send reminders* and *Celebrate milestones on my phone* are under the entry's
   **Configure**.

## Daily use

* **Today list:** To-do in the sidebar → the person's **Today**. Tick a habit to log it (a numeric
  habit gets its full target), untick to undo.
* **Buttons:** each habit has Done, Rest day, Add one (numeric) and Undo today (bad habits: Log
  slip). Use them on a dashboard, in automations, or from a reminder notification.
* **History:** the person's **History** calendar shows done days (✓), rest days (💤) and slips (✕).
* **Reminders:** at each reminder time, if the habit is still due, the phone gets buttons such as
  Done / Rest / Snooze 1 h (numeric: +1; bad habit: Still clean ✓ / Slipped).
* **Milestones:** a badge at 1, 3, 7, 14, 30, 60, 90, 180 and 365 days of streak (good) or days
  clean (bad), with bonus points. Each fires a `tracksince_milestone` event once.
* **Dashboard and automations:** a ready-to-paste dashboard in
  [docs/dashboard.yaml](docs/dashboard.yaml) and examples (morning summary, evening nudge, flash
  a light on a milestone, log from an NFC tag) in [docs/automations.md](docs/automations.md).

Data is saved in `.storage/tracksince.<entry_id>` (history) and in the config entry (settings and
habit definitions); both are included in Home Assistant backups. Removing a person deletes their
history.

## Documentation

| Document | Contents |
|---|---|
| [docs/install.md](docs/install.md) | Install, first setup, updating, troubleshooting |
| [docs/entities.md](docs/entities.md) | Every entity, with example ids |
| [docs/actions.md](docs/actions.md) | Actions, the two events, fields and errors |
| [docs/reminders.md](docs/reminders.md) | Phone reminders: how they work, Android and iOS notes |
| [docs/dashboard.yaml](docs/dashboard.yaml) | Example dashboard (sections view, built-in cards) |
| [docs/automations.md](docs/automations.md) | Example automations |
| [docs/rules.md](docs/rules.md) | The habit rules as implemented |
| [docs/architecture.md](docs/architecture.md) | Entries, subentries, store, runtime |
| [docs/development.md](docs/development.md) | Tests, CI, local setup |

## Development

- Pure logic (`custom_components/tracksince/logic/`) is tested locally on Python 3.13:
  `python -m pip install -r requirements_dev_logic.txt`, then `python -m ruff check .` and
  `python -m pytest`.
- Home Assistant 2026.12 needs Python 3.14 and does not run on Windows, so `tests/ha/` runs in
  GitHub Actions only (skipped automatically when `homeassistant` is not installed).
- CI jobs: `logic`, `ha` (pytest-homeassistant 2026.12.2) and `hassfest`.

See [docs/development.md](docs/development.md).

## Repository layout

```
custom_components/tracksince/   the integration (config flow, store, runtime, sensor/button/todo/calendar)
  logic/                        pure Python, never imports homeassistant (models, schedule, streaks, ...)
tests/logic/                    local pytest tests for the pure logic
tests/ha/                       pytest-homeassistant tests (CI only)
scripts/Deploy-TrackSince.ps1   deploy to the HA config share or build a zip
.github/workflows/ci.yml        CI
hacs.json                       HACS metadata
docs/                           documentation, example dashboard and automations
```

## How this was built

TrackSince for Home Assistant was developed by Niclas Andersson with the help of AI coding
assistants (Anthropic's Claude), which wrote most of the code and documentation under his
direction. The habit rules are covered by automated tests, and the integration is tested in CI
against Home Assistant 2026.12.
