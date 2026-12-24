# Architecture

TrackSince is a pure logic layer (`logic/`, rules in [rules.md](rules.md)) and a thin Home
Assistant layer around it. The Home Assistant layer supplies `today`/`now` (local time) and
persists the results.

## Data

* **Config entry = one person.** `data` has the name and the Home Assistant `person` entity;
  `options` the phones and notification switches. The unique id is the slugified name.
* **Config subentry (type `habit`) = one habit.** `subentry.data` is the definition (name, kind,
  schedule and so on). Editing keeps the kind, start date, order and history.
* **Store** (`.storage/tracksince.<entry_id>`, version 1.1) holds only history, keyed by subentry
  id, so renaming a habit keeps it:

```json
{"habits": {"<subentry_id>": {"entries": {"2026-10-07": {"value": 5, "at": "..."}},
                              "milestones": {"7": "2026-10-07"}}}}
```

## Runtime

`TrackSinceRuntime` (`entry.runtime_data`) joins definitions and history into immutable `Habit`
objects. Every change goes through `async_update_habit`, which applies a pure function, awards
milestones, saves with a delay, refreshes the listeners (entities and notifier) and fires the
events. Buttons, the to-do list and the actions share the one-tap functions in
`logic/mutations.py`, which are idempotent.

Adding, editing or removing a habit, or changing the options, reloads the whole entry, so a runtime
always sees a fixed set of habits. A midnight timer awards milestones reached by time passing and
refreshes the states. Milestones found while loading are held until the notifier is listening.

## Things that are easy to miss

* Actions are registered in `async_setup`, so they exist before any entry is loaded. All targets of
  a call are validated before any is changed.
* Entity unique ids are `<subentry_id>_<key>` or `<entry_id>_<key>`; changing them breaks existing
  installs. States are computed on every write, never stored.
* Habit devices are not linked to the person device with `via_device` (deprecated in 2026.12).
* Archived habits get no entities: setup removes their device.
* Reminders use `notify.mobile_app_*` because `notify.send_message` drops the buttons.
* Subentry flows do not use the reload variant of the finishing call, because the entry already has
  an update listener.
* Schemas use `probatio`, Home Assistant's replacement for `voluptuous`.
