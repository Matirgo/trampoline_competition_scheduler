"""Setting the trampolines down between days: usually not needed, but the organisers can ask for it."""

import pytest

from test_flight_groups import entrants, groups_for
from test_settings import write
from trampoline_scheduler.settings import (
    DaySettings, Settings, SettingsError, TimingSettings, VenueSettings, load_settings, minutes_of,
)
from trampoline_scheduler.timetable import build_timetable, competing_window, day_wide_events

THREE_DAYS = """
[[days]]
name = "Friday"
start = "17:00"
end = "21:00"
has_break = false
{friday}

[[days]]
name = "Saturday"
{saturday}

[[days]]
name = "Sunday"
{sunday}
"""


def three_days(tmp_path, friday="", saturday="", sunday=""):
    return load_settings(write(tmp_path, THREE_DAYS.format(friday=friday, saturday=saturday, sunday=sunday)))


def test_by_default_only_the_last_day_is_set_down(tmp_path):
    friday, saturday, sunday = three_days(tmp_path).days
    assert not friday.setdown and not saturday.setdown


def test_the_organisers_can_set_down_between_particular_days(tmp_path):
    friday, saturday, _ = three_days(tmp_path, saturday="setdown = true\nsetdown_minutes = 10").days
    assert not friday.setdown
    assert saturday.setdown and saturday.setdown_minutes == 10


def test_a_set_down_between_days_takes_the_usual_time_unless_changed(tmp_path):
    settings = three_days(tmp_path, friday="setdown = true")
    friday = settings.days[0]
    assert friday.setdown and friday.setdown_minutes is None
    assert competing_window(friday, settings)[1] == minutes_of("21:00") - settings.timings.setdown_minutes


@pytest.mark.parametrize("text, message", [
    ("setdown = true\nsetdown_minutes = 0", "between 5 and 180"),
    ("setdown = true\nsetdown_minutes = 185", "between 5 and 180"),
    ("setdown = true\nsetdown_minutes = 12", "multiple of 5"),
    ("setdown_minutes = 10", "only used with setdown = true"),
])
def test_unusable_set_downs_between_days_are_errors(tmp_path, text, message):
    with pytest.raises(SettingsError, match=message):
        three_days(tmp_path, saturday=text)


def test_the_last_day_always_ends_with_set_down(tmp_path):
    with pytest.raises(SettingsError, match="last day always ends with set-down"):
        three_days(tmp_path, sunday="setdown = false")


TWO_DAYS = (DaySettings(name="Saturday"), DaySettings(name="Sunday"))
ONE_TRAMPOLINE = VenueSettings(trampolines=1, ultimates=(), dmt_panels=0, tumbling_panels=0)


def events_by_day(days):
    settings = Settings(days=days, venue=ONE_TRAMPOLINE, timings=TimingSettings())
    rows = entrants("Novice Men", 10) + entrants("Elite Men", 5, start_id=100)
    timetable = build_timetable(groups_for(rows, settings), settings)
    return {plan.day.name: [e[2] for e in day_wide_events(plan, settings)] for plan in timetable.days}, timetable


def test_an_earlier_day_has_no_set_down_on_the_timetable_by_default():
    events, _ = events_by_day(TWO_DAYS)
    assert "Set-down" not in events["Saturday"]
    assert events["Sunday"][-2:] == ["Set-down", "Medal ceremony"]


def test_a_set_down_between_days_goes_straight_after_the_last_flight():
    days = (DaySettings(name="Saturday", setdown=True, setdown_minutes=10), DaySettings(name="Sunday"))
    events, timetable = events_by_day(days)
    saturday = timetable.days[0]
    assert events["Saturday"][-1] == "Set-down"
    start, end, _ = day_wide_events(saturday, timetable.settings)[-1]
    assert (start, end - start) == (saturday.last_end, 10)
    assert "Medal ceremony" not in events["Saturday"]
