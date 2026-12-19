# Automation examples

Four ready-to-adapt examples. Replace the example names:

* `todo.niclas_today`: the person's **Today** list (see [entities.md](entities.md)).
* `notify.mobile_app_pixel`: the notify service of your phone (Developer tools → Actions, search
  `notify.mobile_app`).
* `button.stretch_done` and `light.living_room`: your own habit button and light.

Entity ids depend on the names you gave the person and habits, so check them in
Developer tools → States first. The actions and events used here are described in
[actions.md](actions.md). Syntax: the `triggers:` / `trigger:` / `actions:` / `action:` form of
current Home Assistant; `todo.get_items`, `tracksince_milestone` and `tag_scanned` are checked
against the Home Assistant documentation and source, but these examples have not been run on a live
instance, so test each once with **Run actions** before relying on it.

To use one: Settings → Automations & scenes → Create automation → ⋮ → *Edit in YAML*, then paste
the YAML block.

## 1. Morning summary of what is due today

`todo.get_items` returns the unticked items of the Today list. The response is keyed by the
entity id, and each item has `summary` (for example "Water (0/8 glasses)"), `uid` and `status`.

```yaml
alias: TrackSince morning summary
description: Notify at 08:00 with today's open habits
triggers:
  - trigger: time
    at: "08:00:00"
actions:
  - action: todo.get_items
    target:
      entity_id: todo.niclas_today
    data:
      status: needs_action
    response_variable: today
  - variables:
      open_items: "{{ today['todo.niclas_today']['items'] | map(attribute='summary') | list }}"
  - condition: template
    value_template: "{{ open_items | count > 0 }}"
  - action: notify.mobile_app_pixel
    data:
      title: "Habits today"
      message: "{{ open_items | join(', ') }}"
mode: single
```

The `condition` step stops the automation when nothing is due, so you only get a notification on
days with something to do.

## 2. Evening nudge when something is still open

The state of the Today list is the number of unticked items, so a numeric state condition is
enough. This also works without TrackSince's own reminders.

```yaml
alias: TrackSince evening nudge
triggers:
  - trigger: time
    at: "20:30:00"
conditions:
  - condition: numeric_state
    entity_id: todo.niclas_today
    above: 0
actions:
  - action: notify.mobile_app_pixel
    data:
      title: "Still open today"
      message: "{{ states('todo.niclas_today') }} habit(s) left on your list."
mode: single
```

## 3. Flash a light on a new milestone

`tracksince_milestone` fires once for every new badge. Its fields (`habit_name`, `label`, `level`,
`bonus`, `person`) are in [actions.md](actions.md). Here only 30 days and above flash the light;
remove the condition to celebrate every badge.

```yaml
alias: TrackSince milestone light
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
mode: queued
```

(`mode: queued` because several badges can arrive at once, for example when a habit starts with
days already clean.)

## 4. Log a habit from an NFC tag

Scanning a tag with the Companion app (or any tag reader) fires the `tag_scanned` event with the
tag's `tag_id`. Write a tag under Settings → Tags (**Create tag**, then *Write*), copy its id, and
use it here. This example logs *Stretch* as done.

```yaml
alias: TrackSince stretch tag
triggers:
  - trigger: event
    event_type: tag_scanned
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.tag_id == 'A7-6B-90-5F' }}"
actions:
  - action: tracksince.log
    target:
      entity_id: button.stretch_done   # or device_id: <the habit's device>
```

For a numeric habit, add `data: { value: 1 }` to log an amount instead of the whole target, or
use `tracksince.add_value` with `amount: 1`. A tag that is scanned twice logs once; use
`tracksince.undo` with another tag if you want a way back.

## Other ideas

* Call `tracksince.slip` from a button helper with a `trigger` text such as "Stress".
* Trigger on `tracksince_logged` with `event_data: { kind: bad, action: slip }` to send a
  supportive message after a slip (see [actions.md](actions.md)).
* Use `tracksince.get_history` as a response action to build a weekly report.
