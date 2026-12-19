# Development

## Principles

- Habit rules live in `custom_components/tracksince/logic/` as pure Python. Functions take an
  explicit `today: date` or `now: datetime` and never read the clock or import `homeassistant`.
- The Home Assistant layer (config flow, store, runtime, entities, actions, notifications) is thin
  and calls into the logic package.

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

## hassfest and HACS

The `hassfest` job validates `manifest.json`, `strings.json` and translations. HACS validation is
commented out in the workflow because it only works on public repositories; enable it (and add
`brand/icon.png` and releases) when publishing to the Marketplace.

## Deploying

`scripts/Deploy-TrackSince.ps1` mirrors the component to `\\<host>\config\custom_components\tracksince`
(Samba share add-on). `-Zip` builds `dist/tracksince-<version>.zip` instead; `-WhatIf` previews.
After deploying, restart Home Assistant.

Note: run `pytest tests/logic` and `pytest tests/ha` as separate invocations. `tests/logic/conftest.py` stubs the `custom_components.tracksince` package so the logic tests run without Home Assistant, which would clash with the HA tests in the same process.
