"""Constants for the TrackSince integration."""

DOMAIN = "tracksince"

# Config entry (one per person)
CONF_NAME = "name"
CONF_PERSON = "person"
CONF_NOTIFY_DEVICES = "notify_devices"
CONF_NOTIFICATIONS_ENABLED = "notifications_enabled"

# Config subentries (one per habit)
SUBENTRY_HABIT = "habit"

# Storage
STORAGE_VERSION = 1
STORAGE_MINOR_VERSION = 1
SAVE_DELAY_SECONDS = 1

# The nightly refresh runs a few seconds after midnight so the new day is certain to have begun.
MIDNIGHT_REFRESH_SECOND = 5

# Events fired on the Home Assistant bus
EVENT_LOGGED = "tracksince_logged"
# Reserved for the milestone phase (not fired yet).
EVENT_MILESTONE = "tracksince_milestone"

# What happened to a habit day; the ``action`` of the logged event.
ACTION_DONE = "done"
ACTION_REST = "rest"
ACTION_SLIP = "slip"
ACTION_UNDO = "undo"
ACTION_VALUE = "value"
