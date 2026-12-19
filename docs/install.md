# Install

TrackSince is installed by hand as a custom integration: the folder `custom_components/tracksince`
must end up in Home Assistant's `/config/custom_components/`. Requires Home Assistant 2026.12 or
newer. (HACS will be possible when the repository is public.)

## Option A: Samba share (recommended)

1. In Home Assistant: Settings → Add-ons → Add-on store → **Samba share**. Install it, set a
   username and password in its *Configuration*, and start it.
2. On your Windows PC, check that `\\homeassistant.local\config` opens (log in with the Samba
   username and password). If the name does not resolve, use the IP address of Home Assistant.
3. In PowerShell, from the repository folder:

   ```powershell
   .\scripts\Deploy-TrackSince.ps1 -WhatIf                    # preview, copies nothing
   .\scripts\Deploy-TrackSince.ps1                            # deploy to \\homeassistant.local\config
   .\scripts\Deploy-TrackSince.ps1 -HaHost 192.168.1.20       # or give a host name or IP
   ```

   The script mirrors `custom_components\tracksince` with Robocopy (files removed from the repo are
   removed on the share too). Run it again after every update.
4. Restart Home Assistant: Settings → System → Restart (a full restart; reloading is not enough
   the first time).

## Option B: zip file

1. `.\scripts\Deploy-TrackSince.ps1 -Zip` creates `dist\tracksince-<version>.zip`.
2. Install **Studio Code Server** or **File editor** (Settings → Add-ons), upload the zip into
   `/config/custom_components/` and extract it there, so that
   `/config/custom_components/tracksince/manifest.json` exists. Create the `custom_components`
   folder if it is missing.
3. Restart Home Assistant.

## First setup

1. Settings → Devices & services → **Add integration** → search **TrackSince**.
2. Enter the person's name. Optionally pick a Home Assistant `person` entity and, under *Phones to
   notify*, the Companion app device(s) that should get reminders. Repeat the step for each person.
3. On the TrackSince entry choose **Add habit** (good or bad). Each habit becomes a device with
   sensors and buttons; the person gets a score, a level, a **Today** to-do list and a **History**
   calendar. See [entities.md](entities.md).
4. Change phones or switch reminders and milestone notifications off later under the entry's
   **Configure**. A habit is changed from its menu → **Edit habit**.
5. Optional: paste [dashboard.yaml](dashboard.yaml) as a dashboard and add some automations from
   [automations.md](automations.md).

## Updating and removing

* Update: run the deploy script (or upload a new zip) and restart Home Assistant. Settings and
  history are kept.
* Remove: delete the integration entry (this deletes that person's history), then delete the
  `custom_components/tracksince` folder.

## Troubleshooting

* **TrackSince is not in the integration list.** Check that
  `/config/custom_components/tracksince/manifest.json` exists (not
  `custom_components/tracksince/tracksince/...` or `custom_components/custom_components/...`),
  then restart Home Assistant fully. Clear the browser cache if the list still lacks it.
* **The deploy script cannot reach the share.** It prints fallback steps. Check that the Samba
  add-on is running, try the IP address with `-HaHost`, and open `\\<host>\config` in Explorer.
* **"Config flow could not be loaded" or the entry fails to set up.** Read the log: Settings →
  System → Logs, filter on `tracksince` (use *Show raw logs* for the full text).
* **No reminders arrive.** Check that the person has phones chosen and *Send reminders* on, that
  the Companion app is signed in, and see [reminders.md](reminders.md) (battery optimisation on
  Android). A warning is logged once if no phone can be found.
* **Entity ids differ from the documentation.** Ids follow the person and habit names (and the
  language). Look them up in Developer tools → States and adjust dashboards and automations.
