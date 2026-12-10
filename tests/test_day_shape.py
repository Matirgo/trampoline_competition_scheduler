"""Elite warm-ups, the end of the last day, and synchro kept apart from individual trampoline."""

from test_flight_groups import entrants, groups_for
from trampoline_scheduler.settings import (
    DaySettings, FlightSettings, JudgingSettings, Settings, VenueSettings, minutes_of,
)
from trampoline_scheduler.timetable import (
    build_timetable, day_wide_events, flight_lengths, synchro_alongside, warmup_minutes,
)

ONE_TRAMPOLINE = VenueSettings(trampolines=1, ultimates=(), dmt_panels=0, tumbling_panels=0)


def planned(rows, settings, rate=None):
    timetable = build_timetable(groups_for(rows, settings), settings, rate=rate)
    return timetable, timetable.days


def issues(timetable):
    return [issue for issue, _ in timetable.notes]


def synchro_pairs(class_name, count, start_id):
    return [(start_id + n, f"{class_name} A{n:02d} & {class_name} B{n:02d}", "DCU", class_name, "TRS",
             None, False, 1) for n in range(count)]


# ---------------------------------------------------------------------------
# Elite warm-ups
# ---------------------------------------------------------------------------

def test_elites_warm_up_five_minutes_longer_up_to_twenty():
    elite, = groups_for(entrants("Elite Women", 5))
    elite_pro, = groups_for(entrants("Elite-Pro Men", 5))
    advanced, = groups_for(entrants("Advanced Men", 5))
    for normal, longer in ((10, 15), (15, 20), (20, 20)):
        settings = Settings(flights=FlightSettings(warmup_minutes=normal))
        assert warmup_minutes(elite, settings) == warmup_minutes(elite_pro, settings) == longer
        assert warmup_minutes(advanced, settings) == normal
        assert flight_lengths(elite, 1.0, settings)[0][0] == longer


def test_the_first_elite_flight_still_warms_up_straight_after_the_walkout():
    timetable, (day,) = planned(entrants("Novice Men", 15) + entrants("Elite Men", 6, start_id=100),
                                Settings(venue=ONE_TRAMPOLINE))
    elite = next(f for f in day.flights if f.group.name == "Elite Men")
    assert elite.warmup_start == day.walkout_start + 5
    assert elite.start - elite.warmup_start == 20


# ---------------------------------------------------------------------------
# The end of the last day
# ---------------------------------------------------------------------------

def test_the_medal_ceremony_ends_when_the_day_does_with_free_bouncing_before_set_down():
    timetable, (day,) = planned(entrants("Novice Men", 8), Settings(venue=ONE_TRAMPOLINE))
    events = day_wide_events(day, timetable.settings)
    free, set_down, ceremony = events[-3:]
    assert [e[2] for e in (free, set_down, ceremony)] == ["Free bouncing", "Set-down", "Medal ceremony"]
    assert free[0] == day.last_end and free[1] == set_down[0] and set_down[1] == ceremony[0]
    assert ceremony[1] == minutes_of(day.day.end)


def test_flights_get_a_bit_more_time_on_the_last_day_when_there_is_room():
    # One class and a whole day: it gets the most extra time, 3 minutes each.
    timetable, (day,) = planned(entrants("Novice Men", 10), Settings(venue=ONE_TRAMPOLINE))
    [flight] = day.flights
    assert flight.minutes_per_competitor == 3.0
    assert not day.below_preferred


def test_earlier_days_keep_the_preferred_time():
    settings = Settings(days=(DaySettings(name="Saturday"), DaySettings(name="Sunday")), venue=ONE_TRAMPOLINE,
                        flights=FlightSettings(merge_small_flights=False))
    rows = entrants("Novice Men", 10) + synchro_pairs("Synchro Level 1", 10, 100)
    timetable, (saturday, sunday) = planned(rows, settings)
    assert saturday.flights[0].minutes_per_competitor == 2.5
    assert sunday.flights[0].minutes_per_competitor == 3.0


def test_more_time_is_only_given_if_it_works_as_well():
    # A judging score that only gets worse as the day goes on, so longer flights never win.
    def rate(plan):
        return max(f.end for f in plan.flights)
    timetable, (day,) = planned(entrants("Novice Men", 10), Settings(venue=ONE_TRAMPOLINE), rate=rate)
    assert day.flights[0].minutes_per_competitor == 2.5


def test_finish_earliest_keeps_the_ceremony_straight_after_set_down():
    settings = Settings(venue=ONE_TRAMPOLINE, judging=JudgingSettings(goal="finish_earliest"))
    timetable, (day,) = planned(entrants("Novice Men", 8), settings)
    events = day_wide_events(day, timetable.settings)
    assert [e[2] for e in events[-2:]] == ["Set-down", "Medal ceremony"]
    assert events[-2][0] == day.last_end
    assert "Free bouncing" not in [e[2] for e in events]


# ---------------------------------------------------------------------------
# Synchro apart from individual trampoline
# ---------------------------------------------------------------------------

TWO_TRAMPOLINES = VenueSettings(trampolines=2, ultimates=(), dmt_panels=0, tumbling_panels=0)


def test_synchro_runs_apart_from_individual_trampoline_where_it_can():
    rows = entrants("Novice Men", 10) + entrants("Novice Women", 10, start_id=50) + synchro_pairs(
        "Synchro Level 1", 6, 100)
    timetable, (day,) = planned(rows, Settings(venue=TWO_TRAMPOLINES))
    assert synchro_alongside(day.flights) == []
    assert "Synchro alongside individual" not in issues(timetable)


def test_synchro_alongside_individual_is_flagged_when_it_can_t_be_avoided():
    # Competing from 18:00 to 18:45: everything has to run at once.
    settings = Settings(days=(DaySettings(name="Friday", start="17:00", end="19:30", has_break=False),),
                        venue=TWO_TRAMPOLINES)
    rows = entrants("Novice Men", 10) + synchro_pairs("Synchro Level 1", 6, 100)
    timetable, (day,) = planned(rows, settings)
    assert not day.unplaced
    assert synchro_alongside(day.flights)
    assert "Synchro alongside individual" in issues(timetable)
