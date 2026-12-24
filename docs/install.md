# Install

Requires Home Assistant 2026.12 or newer.

## HACS / Marketplace (recommended)

1. Open HACS (the Marketplace in Home Assistant 2026.11 and newer), the three-dot menu at the top
   right → **Custom repositories**.
2. Repository: `https://github.com/nianit/tracksince-ha`, type: **Integration** → **Add**.
3. Find **TrackSince** in the list, open it and choose **Download**.
4. Restart Home Assistant: Settings → System → Restart.

The options below are for installing by hand: the folder `custom_components/tracksince` must end up
in Home Assistant's `/config/custom_components/`.

## By hand: Samba share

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

## By hand: zip file

1. `.\scripts\Deploy-TrackSince.ps1 -Zip` creates `dist\tracksince-<version>.zip`.
2. Install **Studio Code Server** or **File editor** (Settings → Add-ons), upload the zip into
   `/config/custom_components/` and extract it there, so that
   `/config/custom_components/tracksince/manifest.json` exists. Create the `custom_components`
   folder if it is missing.
3. Restart Home Assistant.

After the restart, follow [First setup in the README](../README.md#first-setup). Optionally paste
[dashboard.yaml](dashboard.yaml) as a dashboard and add automations from
[automations.md](automations.md).

## Updating and removing

* Update: HACS offers new releases; by hand, run the deploy script (or upload a new zip) and restart Home Assistant. Settings and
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
