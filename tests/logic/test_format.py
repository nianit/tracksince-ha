"""Swedish and English status texts."""

from factories import TODAY, ago, make_habit

from custom_components.tracksince.logic.format import status_text
from custom_components.tracksince.logic.models import Entry, PerWeekSchedule, WeekdaysSchedule


def test_status_text_swedish() -> None:
    assert status_text(make_habit(log=[0]), TODAY, "sv") == "Klar idag"
    assert status_text(make_habit(log=[1]), TODAY, "sv") == "Ska göras idag"
    assert status_text(make_habit(log=[2]), TODAY, "sv") == "Försenad med 1 dag"
    assert status_text(make_habit(log=[4]), TODAY, "sv") == "Försenad med 3 dagar"
    assert status_text(make_habit(every=3, log=[1]), TODAY, "sv") == "Nästa om 2 dagar"
    assert status_text(make_habit(skip=[0]), TODAY, "sv") == "Vilodag"
    assert status_text(make_habit(kind="bad"), TODAY, "sv") == "Utan återfall"
    assert status_text(make_habit(kind="bad", log=[0]), TODAY, "sv") == "Återfall idag"
    assert status_text(make_habit(start=ago(5)), TODAY, "sv") == "Inte påbörjad"


def test_status_text_numeric_progress() -> None:
    h = make_habit(target=8, unit="glasses", entries={ago(0): Entry(value=3)})
    assert status_text(h, TODAY) == "5 glasses to go"
    assert status_text(h, TODAY, "sv") == "5 glasses kvar"
    no_unit = make_habit(target=8, entries={ago(0): Entry(value=3)})
    assert status_text(no_unit, TODAY) == "5 more to go"


def test_status_text_per_week_and_weekdays_swedish() -> None:
    assert status_text(make_habit(schedule=PerWeekSchedule(3), log=[1]), TODAY, "sv") == (
        "2 kvar den här veckan"
    )
    assert status_text(make_habit(schedule=PerWeekSchedule(1), log=[1]), TODAY, "sv") == (
        "Veckan klar"
    )
    h = make_habit(schedule=WeekdaysSchedule((0, 4)), log=[2])
    assert status_text(h, TODAY, "sv") == "Nästa: Fre"
