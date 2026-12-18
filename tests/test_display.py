"""The display: clubs perform a routine, on the whole floor, with its own judges."""

from dataclasses import replace

import pytest

from test_flight_groups import entrants, groups_for
from test_people import competitor_rows, judge_row, judges
from test_settings import write
from test_timetable import SAMPLE_ROWS, SAMPLE_SETTINGS
from trampoline_scheduler.display import HEAD, choose_display_judges
from trampoline_scheduler.people import build_people
from trampoline_scheduler.settings import (
    DisplayPhase, DisplaySettings, SettingsError, load_settings, minutes_of, settings_from_data,
)
from trampoline_scheduler.timetable import build_timetable, day_wide_events, display_free_bouncing

CLUBS = ("DCU", "UCD", "TCD", "UL")


def with_display(**display):
    defaults = dict(enabled=True, clubs=CLUBS, minutes_per_club=10)
    return replace(SAMPLE_SETTINGS, display=DisplaySettings(**{**defaults, **display}))


def events(settings):
    timetable = build_timetable(groups_for(SAMPLE_ROWS, settings), settings)
    plan = timetable.days[-1]
    return plan, day_wide_events(plan, settings)


def test_there_is_no_display_unless_the_organisers_say_so():
    assert not load_settings().display.enabled
    assert SAMPLE_SETTINGS.display_day is None


def test_the_display_s_length_is_fixed_or_per_club():
    assert DisplaySettings(enabled=True, clubs=CLUBS, minutes_per_club=10).length == 40
    assert DisplaySettings(enabled=True, minutes=60).length == 60
    # A warm-up per club is rounded up to the next 5 minutes.
    assert DisplaySettings(enabled=True, clubs=CLUBS[:3], minutes=30, warmup_minutes_per_club=3).warmup == 10


def test_by_default_the_display_is_at_the_end_just_before_set_down():
    plan, day = events(with_display(setup=DisplayPhase(10), setdown=DisplayPhase(5)))
    names = [e[2] for e in day]
    assert names[-5:] == ["Display set-up", "Display", "Display set-down", "Set-down", "Medal ceremony"]
    display = next(e for e in day if e[2] == "Display")
    assert display[1] - display[0] == 40
    assert all(f.end <= display[0] - 10 for f in plan.flights)


def test_with_a_start_time_nothing_competes_during_the_display():
    settings = with_display(start="11:00", setup=DisplayPhase(10), warmup_minutes=10, setdown=DisplayPhase(10))
    plan, day = events(settings)
    block = (minutes_of("10:40"), minutes_of("11:50"))
    assert ("Display", minutes_of("11:00")) in [(e[2], e[0]) for e in day]
    assert not [f for f in plan.flights if f.warmup_start < block[1] and block[0] < f.end]


def test_competing_can_carry_on_during_the_display_set_up_if_the_organisers_allow_it():
    settings = with_display(start="11:00", setup=DisplayPhase(30, "competing"))
    plan, _ = events(settings)
    setup = (minutes_of("10:30"), minutes_of("11:00"))
    assert [f for f in plan.flights if f.warmup_start < setup[1] and setup[0] < f.end]
    display = (minutes_of("11:00"), minutes_of("11:40"))
    assert not [f for f in plan.flights if f.warmup_start < display[1] and display[0] < f.end]


def test_free_bouncing_can_be_allowed_on_chosen_trampolines_during_the_set_up():
    settings = with_display(setup=DisplayPhase(15, "free_bouncing", (2, 3)))
    plan, _ = events(settings)
    assert sorted(n for _, _, n in display_free_bouncing(plan, settings)) == [2, 3]
    from trampoline_scheduler.timetable import timetable_rows
    rows = timetable_rows(build_timetable(groups_for(SAMPLE_ROWS, settings), settings))
    [setup] = [r for r in rows if r["Activity"] == "Display set-up"]
    assert setup["Panel"] == "All other panels"
    bouncing = {r["Panel"] for r in rows if r["Activity"] == "Free bouncing" and r["Start"] == setup["Start"]
                and r["Panel"].startswith("Trampoline")}
    assert bouncing == {"Trampoline 2", "Trampoline 3"}


def test_the_display_is_read_from_the_settings_file(tmp_path):
    text = ('[display]\nenabled = true\nclubs = ["DCU", "UCD"]\nminutes_per_club = 15\nsetup_minutes = 20\n'
            'setup_floor = "free_bouncing"\nsetup_trampolines = [1]\njudges = 5\nhead_judge = "Ann Byrne"\n')
    display = load_settings(write(tmp_path, '[venue]\ntrampolines = 2\n' + text)).display
    assert (display.length, display.setup, display.judges, display.head_judge) == (
        30, DisplayPhase(20, "free_bouncing", (1,)), 5, "Ann Byrne")


@pytest.mark.parametrize("block, message", [
    ("minutes = 30\nminutes_per_club = 5", "not both or neither"),
    ("minutes_per_club = 20", "between 5 and 15"),
    ("minutes = 30\nsetup_minutes = 65", "between 0 and 60"),
    ("minutes = 30\nsetup_minutes = 7", "multiple of 5"),
    ('minutes = 30\nsetup_floor = "free_bouncing"', "say which trampolines"),
    ('minutes = 30\nday = "Monday"', "isn't one of the competition days"),
    ('minutes = 30\nstart = "08:00"', "doesn't fit"),
])
def test_unusable_display_settings_are_errors(tmp_path, block, message):
    clubs = 'clubs = ["DCU"]\n' if "per_club" in block else ""
    with pytest.raises(SettingsError, match=message):
        load_settings(write(tmp_path, f"[display]\nenabled = true\n{clubs}{block}\n"))


# ---------------------------------------------------------------------------
# Judges
# ---------------------------------------------------------------------------

def people_for_display():
    rows = [(1, "Elena Elite", "DCU", "Elite Women", "TRI", None, False, 1),
            (2, "Nora Novice", "AIT", "Novice Women", "TRI", None, False, 1),
            (3, "Dan Dmt", "LIT", "DMT Level 2", "DMT", None, False, 1),
            (4, "Mark Middle", "NUIG", "Advanced Men", "TRI", None, False, 1)]
    judge_rows = [judge_row(10, "Elena Elite", "DCU"), judge_row(11, "Nora Novice", "AIT"),
                  judge_row(12, "Dan Dmt", "LIT"), judge_row(13, "Mark Middle", "NUIG"),
                  judge_row(14, "Judy Only", "UCC", judge_form="Elite / 2"),
                  judge_row(15, "Pat Performer", "UCD", judge_form="Elite-Pro / 1"),
                  judge_row(16, "Sam Same", "AIT")]
    people, _ = build_people(competitor_rows(*rows), judges(*judge_rows))
    return people


def display_settings(**display):
    data = {"display": {"enabled": True, "clubs": ["UCD"], "minutes": 30, **display}}
    return settings_from_data(data)


def test_the_head_judge_is_the_most_experienced_not_from_a_performing_club():
    panel = choose_display_judges(people_for_display(), display_settings(judges=4))
    head = panel.places[0]
    assert head.role == HEAD
    # Pat judges Elite-Pro but is from UCD, in the display; Elena competes Elite.
    assert head.person.name in ("Elena Elite", "Judy Only")
    assert "Pat Performer" not in [p.person.name for p in panel.places]


def test_the_panel_is_spread_across_clubs_levels_disciplines_and_judge_only():
    panel = choose_display_judges(people_for_display(), display_settings(judges=5))
    chosen = [p.person for p in panel.places]
    assert len({p.club for p in chosen}) == 5  # Sam Same shares AIT with Nora, so isn't needed.
    assert "Sam Same" not in [p.name for p in chosen]
    assert any(not p.is_competing for p in chosen)
    assert any(e.discipline == "DMT" for p in chosen for e in p.entries)


def test_a_performing_club_is_only_used_when_there_is_nobody_else_and_it_is_flagged():
    panel = choose_display_judges(people_for_display(), display_settings(judges=7))
    assert "Pat Performer" in [p.person.name for p in panel.places]
    assert any(issue == "Display judge from a performing club" for issue, _ in panel.notes)


def test_the_organisers_can_name_the_head_judge_or_leave_the_places_blank():
    panel = choose_display_judges(people_for_display(), display_settings(head_judge="Nora Novice"))
    assert panel.places[0].person.name == "Nora Novice"
    panel = choose_display_judges(people_for_display(), display_settings(judge_choice="blank", judges=3))
    assert [p.person for p in panel.places] == [None, None, None]
    assert not panel.notes


def test_picking_again_can_give_a_different_panel():
    people = people_for_display()
    panels = {tuple(p.person.name for p in choose_display_judges(people, display_settings(judges=3,
                                                                                         judge_seed=seed)).places)
              for seed in range(8)}
    assert len(panels) > 1


def test_the_display_s_clubs_are_in_its_block_on_the_timetable(tmp_path):
    from openpyxl import load_workbook

    from test_flight_groups import many_judges
    from trampoline_scheduler.judging import assign_judges
    from trampoline_scheduler.workbook import write_competition_workbook

    settings = with_display()
    people, _ = build_people(competitor_rows(*SAMPLE_ROWS), judges(*many_judges(30)), settings)
    from trampoline_scheduler.flight_groups import build_flight_groups
    timetable = build_timetable(build_flight_groups(people, settings), settings)
    path = tmp_path / "workbook.xlsx"
    write_competition_workbook(path, timetable, assign_judges(timetable, people))
    text = [str(c.value) for row in load_workbook(path)["Timetable"].iter_rows() for c in row if c.value]
    [block] = [t for t in text if t.startswith("DISPLAY: ")]
    assert block.endswith("\nDCU, UCD, TCD, UL")
    assert not any(t.startswith("Display: ") for t in text)  # No separate line for the clubs.
