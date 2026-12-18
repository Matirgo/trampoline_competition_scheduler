"""Organisers fixing a class's day, time, panel or place in the order, then making the timetable again."""

from dataclasses import replace

import pytest

from test_flight_groups import entrants, groups_for
from test_settings import write
from test_timetable import SAMPLE_ROWS, SAMPLE_SETTINGS
from trampoline_scheduler.settings import (
    DaySettings, FixedClass, Settings, SettingsError, load_settings, minutes_of,
)
from trampoline_scheduler.timetable import build_timetable


def timetable_with(*fixes, rows=SAMPLE_ROWS, settings=SAMPLE_SETTINGS):
    settings = replace(settings, fixed=tuple(fixes))
    return build_timetable(groups_for(rows, settings), settings)


def flights_of(timetable, class_name):
    return sorted((f for plan in timetable.days for f in plan.flights
                   if any(c.class_name == class_name for c in f.group.classes)), key=lambda f: f.number)


def test_a_class_can_be_fixed_to_start_competing_at_a_time():
    timetable = timetable_with(FixedClass("Novice Men", start="11:00"))
    first = flights_of(timetable, "Novice Men")[0]
    assert first.start == minutes_of("11:00")
    assert not [n for n in timetable.notes if n[0] == "Fix not kept"]


def test_or_to_start_warming_up_at_a_time():
    timetable = timetable_with(FixedClass("Novice Men", start="11:00", time_is="warmup"))
    assert flights_of(timetable, "Novice Men")[0].warmup_start == minutes_of("11:00")


def test_a_window_keeps_a_class_between_two_times():
    timetable = timetable_with(FixedClass("Novice Women", not_before="14:00"))
    assert flights_of(timetable, "Novice Women")[0].start >= minutes_of("14:00")
    timetable = timetable_with(FixedClass("Intermediate Women", not_after="10:30"))
    assert flights_of(timetable, "Intermediate Women")[0].start <= minutes_of("10:30")
    # Competing can't start before 10:15 (set-up, general warm-up, then the flight's warm-up).
    timetable = timetable_with(FixedClass("Intermediate Women", not_after="10:00"))
    assert flights_of(timetable, "Intermediate Women")[0].start == minutes_of("10:15")
    assert any(issue == "Fix not kept" for issue, _ in timetable.notes)


def test_a_class_can_be_fixed_to_a_panel():
    timetable = timetable_with(FixedClass("Novice Women", panel="Trampoline 3"))
    assert {f.panel.number for f in flights_of(timetable, "Novice Women")} == {3}


def test_a_class_can_go_straight_after_another_on_the_same_trampoline():
    timetable = timetable_with(FixedClass("Novice Men", after="Novice Women", after_how="next"))
    women, men = flights_of(timetable, "Novice Women"), flights_of(timetable, "Novice Men")
    assert men[0].panel == women[-1].panel
    assert men[0].warmup_start == women[-1].end


def test_or_any_time_once_the_other_has_finished():
    timetable = timetable_with(FixedClass("Novice Women", after="Intermediate Women"))
    assert flights_of(timetable, "Novice Women")[0].start >= flights_of(timetable, "Intermediate Women")[-1].end


def test_a_time_that_cant_work_moves_to_the_nearest_and_is_flagged():
    # 12:45 is in the middle of the usual lunch break options; with a fixed break it can't be kept.
    days = (DaySettings(name="Saturday", break_start="12:30"),)
    settings = replace(SAMPLE_SETTINGS, days=days)
    timetable = timetable_with(FixedClass("Novice Men", start="13:00"), settings=settings)
    first = flights_of(timetable, "Novice Men")[0]
    assert first.start != minutes_of("13:00")
    notes = [d for issue, d in timetable.notes if issue == "Fix not kept"]
    assert notes and "Novice Men" in notes[0] and "nearest that works" in notes[0]


def test_a_class_can_be_fixed_to_a_day():
    days = (DaySettings(name="Saturday"), DaySettings(name="Sunday"))
    settings = replace(SAMPLE_SETTINGS, days=days, fixed=(FixedClass("Novice Men", day="Sunday"),))
    timetable = build_timetable(groups_for(SAMPLE_ROWS, settings), settings)
    sunday = timetable.days[1]
    assert any(c.class_name == "Novice Men" for f in sunday.flights for c in f.group.classes)


def test_fixes_for_classes_that_arent_there_are_noted():
    timetable = timetable_with(FixedClass("Advanced Men", start="10:00"))
    assert ("Fix not used", "Advanced Men isn't a class in the competition") in timetable.notes


def test_fixes_are_read_from_the_settings_file(tmp_path):
    text = ('[[fixed]]\nclass = "Novice Men"\nstart = "10:30"\ntime_is = "warmup"\npanel = "trampoline 2"\n\n'
            '[[fixed]]\nclass = "Elite Women"\nafter = "Novice Men"\nafter_how = "next"\n')
    first, second = load_settings(write(tmp_path, '[venue]\ntrampolines = 3\n' + text)).fixed
    assert first == FixedClass("Novice Men", start="10:30", time_is="warmup", panel="Trampoline 2")
    assert second == FixedClass("Elite Women", after="Novice Men", after_how="next")
    assert "straight after Novice Men" in second.describe()


@pytest.mark.parametrize("block, message", [
    ('start = "10:00"\nnot_before = "09:00"', "not both"),
    ('not_before = "12:00"\nnot_after = "10:00"', "not_before must be before not_after"),
    ('panel = "Trampoline 9"', "isn't at the venue"),
    ('day = "Monday"', "isn't one of the competition days"),
    ('after = "Novice Men"', "can't follow itself"),
    ('after = "Novice Women"\nafter_how = "next"\nstart = "10:00"', "leave out start and panel"),
    ('time_is = "lunch"', "time_is must be"),
    ('starts = "10:00"', "unknown setting"),
])
def test_unusable_fixes_are_errors(tmp_path, block, message):
    with pytest.raises(SettingsError, match=message):
        load_settings(write(tmp_path, f'[[fixed]]\nclass = "Novice Men"\n{block}\n'))
