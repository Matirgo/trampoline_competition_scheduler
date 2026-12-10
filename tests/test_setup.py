"""Set-up at the start of a day: usually needed, but sometimes done the day before."""

import pytest

from test_flight_groups import entrants, groups_for
from test_settings import write
from trampoline_scheduler.settings import (
    DaySettings, Settings, SettingsError, VenueSettings, load_settings, minutes_of, needs_setup,
)
from trampoline_scheduler.timetable import build_timetable, competing_window, day_wide_events
from trampoline_scheduler.ui import form_defaults, settings_from_form

ONE_TRAMPOLINE = VenueSettings(trampolines=1, ultimates=(), dmt_panels=0, tumbling_panels=0)


def test_a_day_has_set_up_unless_the_organisers_say_otherwise(tmp_path):
    assert load_settings(write(tmp_path, '[[days]]\nname = "Saturday"\n')).days[0].setup
    assert not load_settings(write(tmp_path, '[[days]]\nname = "Saturday"\nsetup = false\n')).days[0].setup


def test_without_set_up_the_day_starts_with_the_general_warm_up():
    settings = Settings(days=(DaySettings(name="Saturday", setup=False),), venue=ONE_TRAMPOLINE)
    timetable = build_timetable(groups_for(entrants("Novice Men", 8), settings), settings)
    plan = timetable.days[0]
    events = day_wide_events(plan, settings)
    assert "Set-up" not in [e[2] for e in events]
    assert events[0] == (minutes_of("09:00"), minutes_of("09:30"), "General warm-up")
    # Competing can start 30 minutes sooner.
    assert competing_window(plan.day, settings)[0] == minutes_of("09:30")
    assert min(f.warmup_start for f in plan.flights) == minutes_of("09:30")


def test_with_set_up_the_day_starts_with_it():
    settings = Settings(venue=ONE_TRAMPOLINE)
    timetable = build_timetable(groups_for(entrants("Novice Men", 8), settings), settings)
    events = day_wide_events(timetable.days[0], settings)
    assert [e[2] for e in events[:2]] == ["Set-up", "General warm-up"]


def test_the_form_can_leave_out_the_first_day_s_set_up():
    days = [{"name": "Saturday", "start": "09:00", "end": "18:00", "has_break": True},
            {"name": "Sunday", "start": "09:00", "end": "17:00", "has_break": True}]
    saturday, sunday = settings_from_form(form_defaults() | {"days": days, "first_day_setup": False}).days
    assert not needs_setup(saturday)
    assert not needs_setup(sunday, saturday)  # The trampolines stayed up overnight.


def test_the_form_reads_the_first_day_s_set_up_from_the_settings_file():
    assert form_defaults({"days": [{"name": "Saturday", "setup": False}]})["first_day_setup"] is False
    assert form_defaults({})["first_day_setup"] is True


# ---------------------------------------------------------------------------
# Later days: set-up only after a set-down
# ---------------------------------------------------------------------------

def day_events(days):
    settings = Settings(days=days, venue=ONE_TRAMPOLINE)
    rows = entrants("Novice Men", 10) + entrants("Novice Women", 10, start_id=100)
    timetable = build_timetable(groups_for(rows, settings), settings)
    return {plan.day.name: [e[2] for e in day_wide_events(plan, settings)] for plan in timetable.days}, settings


def test_a_day_after_one_with_no_set_down_has_no_set_up():
    events, settings = day_events((DaySettings(name="Saturday"), DaySettings(name="Sunday", end="17:00")))
    assert events["Saturday"][0] == "Set-up"
    assert events["Sunday"][0] == "General warm-up"
    sunday = settings.days[1]
    assert competing_window(sunday, settings)[0] == minutes_of("09:30")


def test_a_day_after_a_set_down_has_set_up():
    days = (DaySettings(name="Saturday", setdown=True, setdown_minutes=10), DaySettings(name="Sunday", end="17:00"))
    events, _ = day_events(days)
    assert events["Saturday"][-1] == "Set-down"
    assert events["Sunday"][0] == "Set-up"


def test_over_three_days_each_day_follows_the_one_before():
    days = (DaySettings(name="Friday", start="17:00", end="21:00", has_break=False, setup=False, setdown=True),
            DaySettings(name="Saturday"), DaySettings(name="Sunday", end="17:00"))
    friday, saturday, sunday = days
    assert [needs_setup(friday), needs_setup(saturday, friday), needs_setup(sunday, saturday)] == [False, True,
                                                                                                   False]


def test_set_up_can_only_be_set_for_the_first_day(tmp_path):
    text = '[[days]]\nname = "Saturday"\n\n[[days]]\nname = "Sunday"\nsetup = true\n'
    with pytest.raises(SettingsError, match="only has set-up when the day before ends with set-down"):
        load_settings(write(tmp_path, text))
