# TrackSince for Home Assistant

TrackSince tracks good and bad habits inside Home Assistant: days since, schedules, rest days,
numeric goals, streaks, points, milestones, reminders and history. One config entry per person,
one config subentry per habit. UI texts are available in English and Swedish.

## Status

**Phase 1 – pure logic.** The habit rules (schedules, rest days, streaks, scoring, milestones,
stats, bad-habit tracking, reminder times, English/Swedish status texts) are implemented in pure
Python in `custom_components/tracksince/logic/` and verified by pytest ports of the original app's
Jest suites. The integration itself still only loads and offers a placeholder "add person" step;
entities, actions and reminders come in the next phases. See [docs/rules.md](docs/rules.md) for the
rules.

## Install (manual, private repo)

1. Install the "Samba share" add-on in Home Assistant, then run
   `scripts/Deploy-TrackSince.ps1` (optionally `-HaHost <name or IP>`; use `-WhatIf` to preview).
2. No Samba? Run `scripts/Deploy-TrackSince.ps1 -Zip`, upload `dist/tracksince-<version>.zip` with
   Studio Code Server or the File editor and extract it into `/config/custom_components/`.
3. Restart Home Assistant (Settings → System → Restart), then add the integration under
   Settings → Devices & services → Add integration → TrackSince.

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
custom_components/tracksince/   the integration (manifest, config flow, strings, translations)
  logic/                        pure Python, never imports homeassistant (models, schedule, streaks, ...)
tests/logic/                    local pytest tests for the pure logic
tests/ha/                       pytest-homeassistant tests (CI only)
scripts/Deploy-TrackSince.ps1   deploy to the HA config share or build a zip
.github/workflows/ci.yml        CI
hacs.json                       HACS metadata
docs/rules.md                   the habit rules as implemented
```
