"""The last resorts: a class's flights across the break, and a competitor in two places at once."""

from test_flight_groups import entrants
from test_judging import judge, small_settings
from test_people import competitor_rows, judges
from trampoline_scheduler.flight_groups import build_flight_groups
from trampoline_scheduler.judging import assign_judges
from trampoline_scheduler.people import build_people
from trampoline_scheduler.settings import DaySettings, FlightSettings, Settings, VenueSettings, minutes_of
from trampoline_scheduler.timetable import (
    across_break, build_timetable, routines, sessions, two_places, two_places_check,
)

SHARED = "Shared Competitor"


def plan(rows, settings):
    people, _ = build_people(competitor_rows(*rows), judges(*[judge(n) for n in range(12)]), settings)
    timetable = build_timetable(build_flight_groups(people, settings), settings)
    return timetable, timetable.days[0], people


def issues(timetable):
    return [issue for issue, _ in timetable.notes]


# ---------------------------------------------------------------------------
# A class across the break
# ---------------------------------------------------------------------------

# One trampoline. Competing runs 10:00 to the break at 11:00, then 12:15 to
# 13:15. Novice Men (24) is two flights of 45 minutes each, warm-up included,
# so the class only fits with one flight on each side of the break.
SPLIT_SETTINGS = Settings(
    days=(DaySettings(name="Saturday", start="09:00", end="14:00", break_start="11:00"),),
    venue=VenueSettings(trampolines=1, ultimates=(), dmt_panels=0, tumbling_panels=0),
    flights=FlightSettings(merge_small_flights=False),
)


def test_a_class_that_only_fits_across_the_break_is_split_between_its_flights():
    timetable, day, _ = plan(entrants("Novice Men", 24), SPLIT_SETTINGS)
    assert not day.unplaced
    first, second = sorted(day.flights, key=lambda f: f.number)
    assert first.panel == second.panel
    assert first.end <= day.break_start
    # The second flight goes first on the panel after the break.
    afternoon = sessions(day.day, SPLIT_SETTINGS, day.break_start)[1][0]
    assert second.warmup_start == afternoon
    assert across_break(day.flights) == {"Novice Men": (1, 2)}
    assert "Class across the break" in issues(timetable)


def test_splitting_around_the_break_comes_before_less_time():
    timetable, day, _ = plan(entrants("Novice Men", 24), SPLIT_SETTINGS)
    assert not day.below_preferred
    assert "Tight day" not in issues(timetable)


def test_a_single_flight_is_never_split():
    # Novice Men (12) is one flight of at least 40 minutes, warm-up included,
    # and each side of the break has only 35.
    settings = Settings(days=(DaySettings(name="Saturday", start="09:00", end="13:10", break_start="10:35"),),
                        venue=SPLIT_SETTINGS.venue, flights=SPLIT_SETTINGS.flights)
    timetable, day, _ = plan(entrants("Novice Men", 12), settings)
    assert [g.name for g in day.unplaced] == ["Novice Men"]


def test_a_class_that_fits_is_not_split():
    settings = Settings(days=(DaySettings(name="Saturday", start="09:00", end="18:00"),),
                        venue=SPLIT_SETTINGS.venue, flights=SPLIT_SETTINGS.flights)
    timetable, day, _ = plan(entrants("Novice Men", 24), settings)
    assert across_break(day.flights) == {}
    assert "Class across the break" not in issues(timetable)


# ---------------------------------------------------------------------------
# A competitor in two places at once
# ---------------------------------------------------------------------------

def shared_rows():
    """Novice Men (10) and DMT Level 1 (6), sharing one competitor."""
    novice = entrants("Novice Men", 9) + [(50, SHARED, "DCU", "Novice Men", "TRI", None, False, 1)]
    dmt = entrants("DMT Level 1", 5, discipline="DMT", start_id=100) + [
        (150, SHARED, "DCU", "DMT Level 1", "DMT", None, False, 1)]
    return novice + dmt


def evening(end):
    """A Friday evening with no break, competing from 18:00, one trampoline and one DMT panel."""
    return Settings(days=(DaySettings(name="Friday", start="17:00", end=end, has_break=False),),
                    venue=VenueSettings(trampolines=1, ultimates=(), dmt_panels=1, tumbling_panels=0),
                    flights=FlightSettings(merge_small_flights=False))


def test_routines_are_in_competing_order_twice_over():
    # A 20-minute flight of 4: each turn is 2.5 minutes, and the second round starts at 10.
    assert routines(0, 20, 4, 0) == [(0, 2.5), (10, 12.5)]
    assert routines(0, 20, 4, 3) == [(7.5, 10), (17.5, 20)]


def test_first_in_one_and_last_in_the_other_keeps_the_routines_apart():
    a, b = (0, 15, 35), (0, 15, 35)  # Same times, 8 in each.
    assert two_places_check(a, 8, 0, b, 8, 7)[0]
    assert not two_places_check(a, 8, 0, b, 8, 0)[0]
    # Both warm-ups are at the same time, so they aren't apart.
    assert two_places_check(a, 8, 0, b, 8, 7)[1] is False


def test_less_time_comes_before_a_competitor_in_two_places():
    # 65 minutes: both flights fit one after the other with 2 minutes each.
    timetable, day, _ = plan(shared_rows(), evening("19:50"))
    assert not day.unplaced
    assert day.below_preferred
    assert two_places(day.flights) == []
    assert "Competitor in two places" not in issues(timetable)


def test_a_competitor_goes_in_two_places_only_when_nothing_else_fits():
    # 40 minutes: the two flights must overlap.
    timetable, day, people = plan(shared_rows(), evening("19:25"))
    assert not day.unplaced
    [(name, first, last, warmups)] = two_places(day.flights)
    assert name == SHARED
    assert first.warmup_start < last.end and last.warmup_start < first.end
    assert first.entries[0].name == SHARED
    assert last.entries[-1].name == SHARED
    assert "Competitor in two places" in issues(timetable)
    assert ("Warm-ups overlap" in issues(timetable)) == (not warmups)
    # Their routines don't overlap.
    apart, _ = two_places_check((first.warmup_start, first.start, first.end), len(first.entries), 0,
                                (last.warmup_start, last.start, last.end), len(last.entries),
                                len(last.entries) - 1)
    assert apart


def test_the_judges_keep_a_competitor_in_two_places_first_and_last():
    settings = evening("19:25")
    settings = Settings(days=settings.days, venue=settings.venue, flights=settings.flights,
                        judging=small_settings().judging)
    timetable, day, people = plan(shared_rows(), settings)
    [(_, first, last, _)] = two_places(day.flights)
    assign_judges(timetable, people)
    assert first.entries[0].name == SHARED
    assert last.entries[-1].name == SHARED


def test_two_entries_in_one_merged_flight_are_not_two_places():
    # One gymnast with a partner in each of Synchro Levels 1 and 2, merged into one flight.
    rows = [(1, f"{SHARED} & Partner A", "DCU", "Synchro Level 1", "TRS", None, False, 1),
            (2, "Pair B1 & Pair B2", "DCU", "Synchro Level 1", "TRS", None, False, 1),
            (3, f"{SHARED} & Partner C", "DCU", "Synchro Level 2", "TRS", None, False, 1),
            (4, "Pair D1 & Pair D2", "DCU", "Synchro Level 2", "TRS", None, False, 1)]
    settings = Settings(venue=VenueSettings(trampolines=1, ultimates=(), dmt_panels=0, tumbling_panels=0))
    timetable, day, _ = plan(rows, settings)
    assert len(day.flights) == 1
    assert two_places(day.flights) == []
    assert "Competitor in two places" not in issues(timetable)


def test_without_room_even_for_the_last_resort_a_class_is_not_placed():
    # 20 minutes is too short for either flight.
    timetable, day, _ = plan(shared_rows(), evening("19:05"))
    assert day.unplaced
    assert "Didn't fit" in issues(timetable)


def test_the_day_still_ends_on_time():
    timetable, day, _ = plan(shared_rows(), evening("19:25"))
    last = minutes_of("19:25") - 15 - 30  # Set-down, then the medal ceremony.
    assert all(f.end <= last for f in day.flights)
