# Architecture

TrackSince is split into a pure logic layer and a thin Home Assistant layer.

```
logic/ (pure Python)            Home Assistant layer
  models  schedule  streaks ...   config_flow.py   person flow, options flow, habit subentry flow
                                  store.py         TrackSinceStore (history on disk)
                                  runtime.py       TrackSinceRuntime (entry.runtime_data)
                                  __init__.py      setup, unload, reload on change, remove
                                  entity.py        base classes (habit device, person device)
                                  sensor.py button.py todo.py calendar.py
```

The logic never imports `homeassistant` and never reads the clock. The Home Assistant layer
supplies `today`/`now` (Home Assistant's local time zone) and persists the results. Rules are in
[rules.md](rules.md).

## Entries and subentries

* **Config entry = one person.** `data = {"name": ..., "person": "person.x"}` (picked from the Home Assistant persons); `options = {"notify_devices": [<device ids>],
  "notifications_enabled": true}` (`notifications_enabled` is written by the options flow, default
  true). The unique id is the
  slugified name, so the same name cannot be added twice. The **Configure** button opens the
  options flow, which replaces the options.
* **Config subentry (type `habit`) = one habit.** `subentry.data` is the habit *definition* in the
  format of `logic.models.definition_to_dict`: `kind`, `name`, `icon`, `points`, `start`,
  `schedule`, `archived`, `order`, `reminders` (`["HH:MM"]`) and, when set, `target`, `unit`,
  `reason`, `cost_per_day`, `minutes_per_day`. The subentry unique id is the slugified
  habit name (unique within the person); the title is the name.

`HabitSubentryFlow` builds the definition through the logic dataclasses, so rules like "a habit
without a target has no unit" live in one place:

* Add (`user`): basics (kind, name, icon, points) → good: schedule type → every N days /
  weekdays / times per week → target, unit and up to three reminders; bad: days already clean,
  reason, cost, minutes and one reminder. A new good habit starts today; a bad habit starts
  `clean_days` ago. `order` is the number of existing habits.
* Edit (`reconfigure`): the same steps with the current values filled in. The kind, the start date,
  the order and all history are kept. An **Archived** switch is added.

## Store

`TrackSinceStore` (`Store`, key `tracksince.<entry_id>`, version 1.1) holds only history:

```json
{"habits": {"<subentry_id>": {"entries": {"2026-10-07": {"value": 5, "at": "..."}},
                              "milestones": {"7": "2026-10-07"}}}}
```

The per-habit dicts are written and read with `history_to_dict` / `history_from_dict`. History is
keyed by subentry id, so renaming a habit does not touch it. `_async_migrate_func` is a stub for
future versions. The file is deleted when the entry is removed.

## Runtime

`TrackSinceRuntime` is stored in `entry.runtime_data` (`type TrackSinceConfigEntry =
ConfigEntry[TrackSinceRuntime]`).

* `async_load()`: reads the Store, drops history of habits that no longer exist, builds
  `habits: dict[subentry_id, Habit]` with `habit_from_dicts(subentry_id, subentry.data, history)`,
  and awards milestones reached by time passing.
* `today()` / `now()`: local date and time from `homeassistant.util.dt`.
* `async_update_habit(subentry_id, fn)`: applies a pure logic mutation (for example
  `lambda h: toggle_day(h, today, now)`), awards new milestones, saves with `async_delay_save`
  (1 s) and calls the listeners. With `action=` (and `day=`) it also fires `tracksince_logged`
  when that day's entry really changed (see Actions and events).
* `async_add_listener(cb) -> unsubscribe`: entities subscribe to refresh (see Entities).
* Midnight: `async_track_time_change(hour=0, minute=0, second=5)` awards milestones that clean runs
  reached and notifies the listeners, so statuses change with the new day.
* Milestones: `_async_handle_awards` fires `tracksince_milestone` for each new award. Awards found in `async_load` are held until `async_start` so the
  notifier (started first, see `__init__.py`) sees them; they are persisted, so a reload does not
  repeat them. The notifier turns the event into a plain celebration notification (tag
  `tracksince_milestone_<habit>`), if `notifications_enabled` and `celebrate_milestones` are on.
* `async_shutdown()`: stops the midnight timer and writes pending changes (called on unload).

## Reminders

`notify.py` holds `TrackSinceNotifier`, created in `async_setup_entry` after `runtime.async_start()`
and stopped through `entry.async_on_unload`. It subscribes to the runtime listeners (reschedule on
every change and at midnight), to `mobile_app_notification_action` (button taps) and to
`tracksince_logged` (clear the notification). One `async_track_point_in_time` timer per habit
for its next reminder; sends go to `notify.mobile_app_<slug>` services resolved from the options'
device ids. Details in [reminders.md](reminders.md).

## Entities

Entities are created per platform in `async_setup_entry`: person entities without a subentry id,
habit entities with `async_add_entities(..., config_subentry_id=subentry.subentry_id)`, so Home
Assistant ties them (and the habit's device) to the subentry and removes them with it. The full
list is in [entities.md](entities.md).

* **Base classes** (`entity.py`): `TrackSinceHabitEntity` (device `(tracksince, <subentry_id>)`,
  unique id `<subentry_id>_<key>`) and `TrackSincePersonEntity` (device `(tracksince, <entry_id>)`,
  unique id `<entry_id>_<key>`). Both use `has_entity_name`, a `translation_key` equal to the key,
  never poll, and subscribe to the runtime in `async_added_to_hass`, so every change and the
  midnight refresh rewrites their state. Habit devices are not linked to the person device with
  `via_device` (deprecated in 2026.12, needs a registry id).
* **State is computed, not stored:** sensors call the logic (`days_since`, `status`,
  `current_run`, `best_streak`, `best_run`, `habit_score`, `total_score`, `level`, `savings`) with the
  runtime's `today()` on every write. The status sensor adds `rest` (a good habit with a rest day
  today) to the logic statuses.
* **Writing:** buttons and the to-do list call `runtime.async_update_habit` with the one-tap
  mutations in `logic/mutations.py` (`mark_done`, `mark_rest`, `mark_slip`, `add_one`,
  `undo_day`). They are idempotent, so a repeated press changes nothing; undo is separate.
* **To-do "Today":** only `UPDATE_TODO_ITEM` is supported. The items are rebuilt from the habits
  (`is_on_today`, attention order) on every runtime update. Checking logs today, unchecking removes
  today's entry. Add and remove are rejected by Home Assistant (feature not supported) and, if
  reached anyway, with a translated error.
* **Calendar "History":** all-day events built from each habit's entries for the requested range.
  `event` is always `None` (history only), so the state is always `off`.
* **Archived habits** get no entities. Setup removes the device (and with it any entities) of
  archived habits, so archiving in *Edit habit* cleans up after the reload, and un-archiving
  recreates them. Their points stay in the person's score (an archived
  bad habit's clean days keep counting) and their history stays in the calendar.
* **Translations:** names live under `entity.<platform>.<key>.name` (plus `state` for the status
  enum and `exceptions`); `icons.json` has an icon per key and per status state. The days-since
  sensor uses the habit's own icon.

## Actions and events

`services.py` registers the actions once, in `async_setup_services(hass)` called from the
integration's `async_setup` (so they exist before any entry is loaded). The schemas use `probatio`
with `cv.TARGET_SERVICE_FIELDS`; `services.yaml` describes the fields for the UI (target selectors
are limited to this integration) and names and descriptions live in the translations.

* **Target resolution** (`_resolve_targets`): a `device_id` goes through
  `helpers.service.async_get_device_and_config_entry`, and the `(tracksince, <subentry_id>)`
  identifier gives the habit; an `entity_id` goes through the entity registry
  (`config_entry_id` + `config_subentry_id`). Person devices/entities, other integrations'
  devices/entities, unknown ids, archived habits and unloaded entries raise a translated
  `ServiceValidationError`. Area, floor and label targets are not expanded.
* **Validate first, then apply:** every targeted habit is checked (kind, numeric, day not in the
  future, bad-habit day not before the start via `logic.schedule.can_log`) before any is changed,
  so a multi-target call is all or nothing.
* **Mutations** are the pure functions in `logic/mutations.py` and `logic/schedule.py`
  (`mark_done`, `set_value`, `mark_rest`, `record_slip`, `undo_day`, `add_value`), applied through
  `runtime.async_update_habit`.
* **Events:** `async_update_habit(..., action=, day=)` fires `tracksince_logged` after the change
  is stored, only if the entry of that day differs from before (so repeated presses and undoing an
  empty day are silent). Buttons and the to-do list pass their action too, so every route fires it.
  `tracksince_milestone` is fired by `_async_handle_awards` for every new award.
* **`get_history`** is registered with `SupportsResponse.ONLY` and builds its answer from
  `logic/history.py` plus the same logic functions the sensors use.

## Data flow

```
config flow ──► entry (name, options)         subentry flow ──► subentry.data (definition)
                         │                                              │
                         └────────────── async_setup_entry ─────────────┘
                                          │  Store history
                                          ▼
                              TrackSinceRuntime.habits  (logic Habit objects)
                                          ▲  │
   buttons / to-do / actions ─────────────┘  └──► listeners ──► entities refresh
                          async_update_habit ──► Store (delayed save)
```

Adding, editing or removing a habit, or changing the options, triggers the entry's update listener,
which reloads the entry: unload writes pending history, setup builds a fresh runtime. A runtime
therefore always sees a fixed set of habits.

## Home Assistant 2026.12 notes

* Schemas use `probatio` (Home Assistant's replacement for `voluptuous`; same API) and the
  selectors in `homeassistant.helpers.selector`.
* Subentry flows finish with `async_create_entry(..., unique_id=...)` or
  `async_update_and_abort(...)`. The reload variant is not used because the entry has an update
  listener.
* Texts live in `strings.json` (`config`, `options`, `config_subentries.habit`, `selector`) with
  English and Swedish translations in `translations/`.
