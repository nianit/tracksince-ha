"""Constants for the TrackSince integration."""

DOMAIN = "tracksince"

# Config entry (one per person)
CONF_NAME = "name"
CONF_PERSON = "person"
CONF_NOTIFY_DEVICES = "notify_devices"

# Config subentries (one per habit)
SUBENTRY_HABIT = "habit"

# Storage
STORAGE_VERSION = 1
STORAGE_MINOR_VERSION = 1
SAVE_DELAY_SECONDS = 1

# The nightly refresh runs a few seconds after midnight so the new day is certain to have begun.
MIDNIGHT_REFRESH_SECOND = 5
