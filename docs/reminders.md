# Reminders

Phase 5. Implemented in `custom_components/tracksince/notify.py` (`TrackSinceNotifier`, one per
person/config entry), with the pure rules in `logic/reminders.py`.

## Choosing the phones

The person's **Configure** page has *Phones to notify*: devices of the `mobile_app` integration
(the Home Assistant Companion app). They are stored as device ids in `options["notify_devices"]`.
*Send reminders* (`options["notifications_enabled"]`, default on) switches the person's reminders
off entirely.

Notifications are sent through the **legacy** `notify.mobile_app_<device>` services, because the
newer `notify.send_message` drops `data.actions` and the buttons would be lost. The service name
is resolved at send time: device id → device registry → its `mobile_app` config entry →
`mobile_app_` + `slugify(device_name)` (how Home Assistant names the legacy targets). Phones whose
service does not exist (for example the Companion app is not set up yet after a restart) are
skipped. If none resolve, one warning is logged per start; nothing else happens.

## Scheduling

* For every non-archived habit with reminder times, `reminder_times` computes the upcoming moments
  within a **14 day horizon** (`REMINDER_HORIZON_DAYS`). Only the **next** one is scheduled, with
  `async_track_point_in_time`: one timer per habit, so the number of timers never grows.
* Which days count: a good habit only on days it is due (a habit done or rested today gets no more
  reminders today; "every N days" habits are reminded from the day they are due, every day until
  done); a bad habit every day, except today once it has slipped. Days before the start are skipped.
* Everything is rescheduled when a habit changes, at midnight (both through the runtime
  listeners), and when the entry is reloaded (options or habits edited). All timers are cancelled
  on unload.
* When a timer fires the habit is checked again (`is_due_now`). If it was handled in the
  meantime (logged, rested, slipped, archived) nothing is sent. Then the next reminder is scheduled.
* Times are Home Assistant's local time. Because HA decides when to send (not the phone), an
  overdue reminder is not repeated unless it is one of the habit's reminder times or snoozed.

## The notification

* Title and message: `notification_content`, in Swedish when the Home Assistant language starts
  with `sv`, otherwise English. Button texts are a small dictionary in `notify.py` (they are sent to
  the phone as plain text, so Home Assistant's frontend translations are not involved).
* Data: `tag` = `tracksince_<habit id>` (a new reminder replaces the previous one of the same
  habit), `group` = `tracksince`, `channel` = `TrackSince`, `actions` (at most three, the Android
  limit).
* Button ids: `TRACKSINCE_<ACTION>_<habit id>_<yyyy-mm-dd>` with ACTION one of `DONE`, `REST`,
  `SNOOZE`, `PLUS`, `CLEAN`, `SLIP`. The prefix keeps other integrations' notification actions out;
  the day makes stale taps safe.

## Taps

A tap arrives as the `mobile_app_notification_action` event. Each person's notifier handles ids
that name one of its own habits and ignores everything else.

| Button | Effect |
|---|---|
| Done | `mark_done` for the day (numeric: full target), fires `tracksince_logged` |
| Rest | rest day (`mark_rest`) |
| +1 | adds one to today's amount (numeric habits) |
| Still clean ✓ | acknowledges only; nothing is logged (a clean day needs no entry) |
| Slipped | logs a slip |
| Snooze 1 h | sends the reminder again after an hour (`async_call_later`), if still due then |

**Stale taps** (the notification is from an earlier day): Done, Rest and Slipped still log the day
the notification was about, as long as that day can be logged (not in the future, bad habits not
before their start). +1 and Snooze are ignored for old days. Unknown habits and malformed ids are
ignored.

## Clearing

Every route that logs a habit fires `tracksince_logged`. When the event is for today and the habit
needs no more reminders today (a partial amount or an undo still does), the notifier cancels a
pending snooze and sends `message: clear_notification` with the
habit's `tag` to the phones, so a reminder disappears after you log from the dashboard too.

## Android notes

* Notifications are sent as normal-priority pushes; Android may **delay** them (Doze, battery
  saver). Exempt the Companion app from battery optimisation if reminders arrive late.
* The notification channel is **TrackSince**; sound, vibration and importance are controlled in the
  Android notification settings of that channel.
* Home Assistant must be able to reach the phone's push service. Reminders are sent by Home Assistant
  at the time; a phone that is offline gets them when it reconnects, if the push service still holds
  them.
* iOS: the Companion app documentation describes actionable notifications (`data.actions` with an
  `action` id and a `title` per button) for both Android and iOS, so the buttons should work there
  too; TrackSince only uses those two common keys and keeps to three buttons. **Tested on Android
  only; iOS is untested.** (Source: the Companion app's *Actionable notifications* page.)

## Tests

`tests/logic/test_reminders.py` covers the pure helpers (`is_due_now`, `next_reminder`,
`parse_action_id`). `tests/ha/test_notify.py` mocks `notify.mobile_app_pixel`, moves time and fires
the action events.
