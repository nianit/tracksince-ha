# Development

## Principles

- Habit rules live in `custom_components/tracksince/logic/` as pure Python. Functions take an
  explicit `today: date` or `now: datetime` and never read the clock or import `homeassistant`.
- The Home Assistant layer (config flow, store, runtime, entities, actions, notifications) is thin
  and calls into the logic package.
- Logic is stdlib only, fully type-hinted, and must run on Python 3.13 and 3.14. Habits are frozen
  dataclasses; mutations return new objects (`dataclasses.replace`). Day keys are `datetime.date`.
- Rules are documented in [rules.md](rules.md). Rounding is half-up (`round_half_up`, not
  Python's `round`).

## Logic tests

`tests/logic/` uses a fixed `TODAY = date(2026, 10, 7)` (a Wednesday) and `NOW = 12:00` that same
day, with the `make_habit`/`ago` helpers in `tests/logic/factories.py`. When you change a rule,
change the test that pins it in the same commit.

## Local setup (Windows, Python 3.13)

```powershell
python -m pip install -r requirements_dev_logic.txt
python -m ruff check .
python -m pytest
```

`pytest` collects `tests/ha/` too, but `tests/ha/conftest.py` uses `pytest.importorskip` so those
tests are skipped when Home Assistant is not installed.

## Home Assistant tests (CI)

Home Assistant 2026.12 requires Python >= 3.14.2 and does not run on Windows. The
`ha` job in `.github/workflows/ci.yml` installs
`requirements_test_ha.txt` (`pytest-homeassistant==2026.12.2`, which pins
`homeassistant==2026.12.2`) on Python 3.14 and runs `pytest tests/ha`. The `hass` fixture enables
custom integrations, so no extra conftest is needed.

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
`helpers/event.py`); when a CI run fails, compare with those files first.

## hassfest and HACS

The `hassfest` job validates `manifest.json`, `strings.json` and translations. The `hacs` job checks
what HACS needs from the repository.

## Releasing

Raise `version` in `manifest.json`, push, and when CI is green create a GitHub release with the same
version as its tag (`v0.2.0`). HACS offers releases to users; a tag alone is not enough.

## Deploying

`scripts/Deploy-TrackSince.ps1` mirrors the component to `\\<host>\config\custom_components\tracksince`
(Samba share add-on). `-Zip` builds `dist/tracksince-<version>.zip` instead; `-WhatIf` previews.
After deploying, restart Home Assistant.

Note: run `pytest tests/logic` and `pytest tests/ha` as separate invocations. `tests/logic/conftest.py` stubs the `custom_components.tracksince` package so the logic tests run without Home Assistant, which would clash with the HA tests in the same process.
