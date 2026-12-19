# Actions and events

TrackSince registers six actions under the `tracksince` domain and fires one event on the bus.
They work for automations, scripts, dashboards (tap actions) and the Developer tools.

## Choosing the habit (target)

Every action needs a **target**: the habit's **device** (`device_id`) or **any entity of the habit**
(`entity_id`, for example its *Done* button or its *Status* sensor). Several habits can be targeted
in one call, also from different persons. In the UI, pick the habit under *Choose device* or
*Choose entity*.

Not accepted (translated `ServiceValidationError`):

* a person device or a person entity (score, level, *Today* list, *History* calendar),
* devices and entities of other integrations, unknown ids, archived habits,
* area, floor and label targets are not expanded; name the habit instead,
* no target at all.

All targets are checked before anything is changed, so a call with one invalid habit changes none.

## Days

`day` is optional everywhere and defaults to **today** (Home Assistant's time zone). A day must
not be in the future. A bad habit cannot be logged before the day it was started.

## Actions

### `tracksince.log`: good habit done

| Field | Meaning |
|---|---|
| `day` | The day to log (default today). |
| `value` | Amount for the day. Only for habits with a daily target. Leave out to log the full target. |

A plain habit is marked done; a rest day on that day is replaced. Doing it twice changes nothing.
`value: 0` clears the amount. Event `action`: `done` (no `value` field) or `value`.

```yaml
action: tracksince.log
target:
  entity_id: button.stretch_done
```

```yaml
action: tracksince.log
target:
  device_id: 0123456789abcdef0123456789abcdef   # the "Water" habit
data:
  value: 5
  day: "2026-12-18"
```

Errors: a bad habit (`good_habits_only`), `value` on a habit without a target (`not_numeric`).

### `tracksince.rest`: good habit rest day

Marks the day as a rest day (replaces a done entry). Rest days do not reset *days since* and
extend the interval goal. Field: `day`. Event `action`: `rest`. Errors: a bad habit.

### `tracksince.slip`: bad habit slip

| Field | Meaning |
|---|---|
| `day` | The day of the slip (default today, not before the habit's start). |
| `trigger` | What led to it, for example `Stress`. |
| `note` | Free text. |

Resets *days since* and the clean run. Logging again on a day that already has a slip without
trigger and note keeps it as it is; with a trigger or note, they are added or updated. Event
`action`: `slip`. Errors: a good habit (`bad_habits_only`).

```yaml
action: tracksince.slip
target:
  entity_id: button.sugar_log_slip
data:
  trigger: "Coffee break"
```

### `tracksince.undo`: clear a day

Removes whatever is logged on the day: done, an amount, a rest day or a slip. Works for both kinds
of habit. Does nothing (and fires no event) when the day has no entry. Field: `day`.
Event `action`: `undo`.

### `tracksince.add_value`: add an amount

| Field | Meaning |
|---|---|
| `amount` | How much to add (default 1). Negative subtracts; the total never goes below 0. |
| `day` | The day to add to (default today). |

Only for habits with a daily target. Reaching the target makes the day done. Event `action`:
`value`, with the new total of the day in `value`. Errors: `not_numeric`, `good_habits_only`.

```yaml
action: tracksince.add_value
target:
  entity_id: button.water_add_one
data:
  amount: 2
```

### `tracksince.get_history`: read data back

Returns data (use `response_variable`); it cannot be called without reading the response.

| Field | Meaning |
|---|---|
| `start` | First day to include (default: the beginning). |
| `end` | Last day to include (default: the end). |

The response is keyed by habit id (the subentry id; unique and stable when the habit is renamed):

```yaml
action: tracksince.get_history
target:
  device_id: 0123456789abcdef0123456789abcdef
data:
  start: "2026-12-01"
response_variable: history
```

```yaml
01KABCDEF...:
  person: Niclas
  name: Stretch
  kind: good            # or bad
  days_since: 0
  status: ok            # ok, due, overdue, slipped or rest
  current_run: 3        # current streak (good) or days clean (bad)
  best: 7               # best streak (good) or best clean run (bad)
  points: 42            # day points plus milestone bonus
  entries:              # oldest first, within start..end
    - day: "2026-12-17"
      type: done        # done, partial (below target), rest or slip
      at: "2026-12-17T08:12:44+01:00"
    - day: "2026-12-19"
      type: done
      value: 5          # numeric habits only
```

Slips can also carry `trigger` and `note`. Errors: `start` after `end` (`invalid_range`).

## Event: `tracksince_logged`

Fired whenever the entry of a habit day really changes, **whichever way it was logged**: a
button, the *Today* list or any action. Pressing *Done* twice fires once; undoing an empty day
fires nothing.

| Field | Meaning |
|---|---|
| `entry_id` | The person's config entry id. |
| `person` | The person's name. |
| `habit_id` | The habit's id (as in `get_history`). |
| `habit_name` | The habit's name. |
| `kind` | `good` or `bad`. |
| `action` | `done`, `rest`, `slip`, `undo` or `value`. |
| `day` | The logged day, ISO date (may be in the past). |
| `value` | New amount of the day. Only for numeric habits and the `done`/`value` actions. |

## Event: `tracksince_milestone`

Fired once for every **new** milestone badge of a habit. A level that is already stored never
fires again (not after a restart, not when history is edited, not when a streak breaks and
returns). Levels reached by time passing (a clean run at midnight) fire too. A habit that starts
with days already clean fires every level it passes at once, lowest first.

| Field | Meaning |
|---|---|
| `entry_id` | The person's config entry id. |
| `person` | The person's name. |
| `habit_id` | The habit's id (as in `get_history`). |
| `habit_name` | The habit's name. |
| `kind` | `good` or `bad`. |
| `level` | The level reached, in days: 1, 3, 7, 14, 30, 60, 90, 180 or 365. |
| `label` | English label, for example `1 week`. |
| `day` | The day the badge was awarded, ISO date. |
| `bonus` | Bonus points of this badge: points per day × level ÷ 2, rounded half up. |

Example: flash a light for a new badge.

```yaml
automation:
  - alias: Celebrate a milestone
    triggers:
      - trigger: event
        event_type: tracksince_milestone
    conditions:
      - condition: template
        value_template: "{{ trigger.event.data.level >= 30 }}"
    actions:
      - action: light.turn_on
        target:
          entity_id: light.living_room
        data:
          flash: long
          color_name: gold
```

### Automation example

Cheer on a good habit and nudge after a slip:

```yaml
automation:
  - alias: "TrackSince feedback"
    triggers:
      - trigger: event
        event_type: tracksince_logged
        event_data:
          action: done
      - trigger: event
        event_type: tracksince_logged
        event_data:
          action: slip
    actions:
      - action: notify.notify
        data:
          message: >-
            {% if trigger.event.data.action == 'slip' %}
              {{ trigger.event.data.person }} slipped on {{ trigger.event.data.habit_name }}.
              Tomorrow is a new day.
            {% else %}
              {{ trigger.event.data.person }} did {{ trigger.event.data.habit_name }}!
            {% endif %}
```

Log from a motion sensor or NFC tag:

```yaml
automation:
  - alias: "Stretch done when the mat is used"
    triggers:
      - trigger: state
        entity_id: binary_sensor.yoga_mat_in_use
        to: "on"
    actions:
      - action: tracksince.log
        target:
          entity_id: button.stretch_done
```
