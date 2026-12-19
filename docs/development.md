# Development

## Principles

- Habit rules live in `custom_components/tracksince/logic/` as pure Python. Functions take an
  explicit `today: date` or `now: datetime` and never read the clock or import `homeassistant`.
- The Home Assistant layer (config flow, store, runtime, entities, actions, notifications) is thin
  and calls into the logic package.
- Logic is stdlib only, fully type-hinted, and must run on Python 3.13 and 3.14. Habits are frozen
  dataclasses; mutations return new objects (`dataclasses.replace`). Day keys are `datetime.date`.
- Rules are documented in [rules.md](rules.md). They are ported from the TypeScript app
  (`habit-tracker/src/logic`), so behaviour must stay identical to it, including edge cases such as
  half-up rounding (`round_half_up`, not Python's `round`).

## Logic tests

`tests/logic/` mirrors the app's Jest suites (`test_logic.py`, `test_schedule.py`,
`test_numeric.py`, `test_badhabits.py`, `test_milestones.py`, `test_stats.py`,
`test_reminders.py`, `test_organisation.py`, `test_mutations.py`) with the same inputs and expected numbers, plus
`test_models.py` (dict round-trips) and `test_format.py` (Swedish texts). They use a fixed
`TODAY = date(2026, 10, 7)` (a Wednesday) and `NOW = 12:00` that same day, defined with the
`make_habit`/`ago` helpers in `tests/logic/factories.py`. When you change a rule, change the test
that pins it in the same commit.

## Local setup (Windows, Python 3.13)

```powershell
python -m pip install -r requirements_dev_logic.txt
python -m ruff check .
python -m pytest
```

`pytest` collects `tests/ha/` too, but `tests/ha/conftest.py` uses `pytest.importorskip` so those
tests are skipped when Home Assistant is not installed.

## Home Assistant tests (CI)

Home Assistant 2026.12 requires Python >= 3.14.2 and does not run on Windows, and this machine has
neither WSL nor Docker. The `ha` job in `.github/workflows/ci.yml` installs
`requirements_test_ha.txt` (`pytest-homeassistant==2026.12.2`, which pins
`homeassistant==2026.12.2`) on Python 3.14 and runs `pytest tests/ha`. The `hass` fixture enables
custom integrations, so no extra conftest is needed.

### What the HA tests cover (phase 2)

* `test_config_flow.py`: creating a person, duplicate names, the options flow.
* `test_subentry_flow.py`: adding good (interval, weekdays, times per week) and bad habits,
  validation errors, editing a habit without losing its history or start date.
* `test_runtime.py`: building habits from subentries and the Store, saving and reloading history,
  listeners, milestones, the midnight refresh (`async_fire_time_changed`), cleanup of removed
  habits and of the Store file.

### What the HA tests cover (phase 3)

* `test_sensor.py`: the sensors of good, bad and numeric habits (values, units, options), the rest
  status, person score and level, one device per habit, archived habits without entities.
* `test_button.py`: every button (`button.press`) and the sensors that follow; repeated presses.
* `test_todo.py`: which habits are listed, `todo.update_item` to check and uncheck (numeric habits
  get their target), add/remove rejected.
* `test_calendar.py`: `calendar.get_events` returns done, rest and slip days for the range.
* `test_day_rollover.py`: with the `freezer` fixture (pytest-freezer) the time moves past midnight
  and `async_fire_time_changed` makes days since, status and the to-do list change.

Shared fixtures are in `tests/ha/conftest.py`: `make_entry([Habit, ...])` creates a person with
habit subentries (the `Habit.id` becomes the subentry id), `setup_entry(entry)` sets it up, and an
autouse fixture unloads loaded entries after each test so no timers linger. History can be
pre-seeded through the `hass_storage` fixture under the key `tracksince.<entry_id>`.
`entity_id(platform, unique_id)` finds an entity id through the registry (unique ids are
`<subentry_id>_<key>` for habits and `<entry_id>_<key>` for the person), so tests do not depend on
how names are slugified.

### Home Assistant API notes

Home Assistant 2026.12 replaced `voluptuous` with `probatio`, so config flows import `probatio`
(`probatio.Schema`, `probatio.Required`, `probatio.Optional`). The HA layer was written against the
2026.12.2 sources (`config_entries.py`, `helpers/selector.py`, `helpers/storage.py`,
`helpers/event.py`) because it cannot be run on this machine; when a CI run fails, compare with
those files first.

## hassfest and HACS

The `hassfest` job validates `manifest.json`, `strings.json` and translations. HACS validation is
commented out in the workflow because it only works on public repositories; enable it (and add
`brand/icon.png` and releases) when publishing to the Marketplace.

## Deploying

`scripts/Deploy-TrackSince.ps1` mirrors the component to `\\<host>\config\custom_components\tracksince`
(Samba share add-on). `-Zip` builds `dist/tracksince-<version>.zip` instead; `-WhatIf` previews.
After deploying, restart Home Assistant.

Note: run `pytest tests/logic` and `pytest tests/ha` as separate invocations. `tests/logic/conftest.py` stubs the `custom_components.tracksince` package so the logic tests run without Home Assistant, which would clash with the HA tests in the same process.
