"""Pure habit logic. Must never import homeassistant.

Modules (all stdlib only, Python 3.13+):

* ``models``     - dataclasses (Habit, Entry, schedules) and JSON-compatible dict conversion
* ``dates``      - day helpers (weeks start on Monday)
* ``schedule``   - entries, days since, status and the entry mutations
* ``streaks``    - streaks, best/clean runs
* ``scoring``    - points, levels, attention order
* ``milestones`` - badges and bonus points
* ``badhabits``  - savings, logging a slip
* ``history``    - plain-data history for the ``get_history`` action
* ``reminders``  - which days/times a reminder is due, notification texts
* ``format``     - short status texts in English and Swedish
* ``mutations``  - one-tap day actions (done, rest, slip, +1, undo) used by buttons and to-do

Functions never read the clock: they take an explicit ``today: date`` or ``now: datetime``.
"""
