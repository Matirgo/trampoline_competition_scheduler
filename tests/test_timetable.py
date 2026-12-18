"""The timetable."""

import pytest

from test_flight_groups import entrants, groups_for
from trampoline_scheduler.settings import (
    DaySettings, FlightSettings, JudgingSettings, Settings, TimingSettings, VenueSettings, minutes_of,
)
from trampoline_scheduler.timetable import (
    build_timetable, competing_minutes, competing_window, timetable_rows,
)

EARLIEST = JudgingSettings(goal="finish_earliest")


def plan_for(rows, settings):
    timetable = build_timetable(groups_for(rows, settings), settings)
    return timetable, timetable.days[0]


def overlapping(a, b):
    return a[0] < b[1] and b[0] < a[1]


SAMPLE_ROWS = (
    entrants("Novice Women", 14) + entrants("Novice Men", 13, start_id=100)
    + entrants("Intermediate Women", 26, start_id=200) + entrants("Elite Women", 5, start_id=300)
    + entrants("Elite-Pro Women", 4, start_id=400)
    # Three people who also do DMT, so their flights must not overlap.
    + [(500 + n, f"Novice Women Competitor {n:02d}", "DCU", "DMT Level 1", "DMT", None, False, 1) for n in range(3)]
)
SAMPLE_SETTINGS = Settings(venue=VenueSettings(trampolines=3, ultimates=(1,), dmt_panels=1),
                           flights=FlightSettings(merge_small_flights=False))


@pytest.fixture(params=["fewest_judges", "finish_earliest"])
def sample(request):
    settings = Settings(venue=SAMPLE_SETTINGS.venue, flights=SAMPLE_SETTINGS.flights,
                        judging=JudgingSettings(goal=request.param))
    return plan_for(SAMPLE_ROWS, settings)


def test_everything_is_placed_on_five_minute_marks(sample):
    timetable, plan = sample
    assert not timetable.unplaced
    assert len(plan.flights) == 8  # Intermediate Women (26) is three flights.
    for flight in plan.flights:
        assert flight.warmup_start % 5 == 0 and flight.start % 5 == 0 and flight.end % 5 == 0


def test_flights_stay_inside_the_day_and_out_of_the_break(sample):
    timetable, plan = sample
    t = timetable.settings.timings
    first = minutes_of(plan.day.start) + t.setup_minutes + t.general_warmup_minutes
    # The only day is the last, so it ends with set-down and the medal ceremony.
    last = minutes_of(plan.day.end) - t.setdown_minutes - t.medal_ceremony_minutes
    for flight in plan.flights:
        assert first <= flight.warmup_start and flight.end <= last
        if plan.break_start is not None:
            # Elite flights may warm up straight after the walkout, during
            # everyone else's warm-up after the break.
            after = plan.break_start + t.break_minutes + t.elite_walkout_minutes
            if flight.group.level < 5:
                after += t.after_break_warmup_minutes
            assert not overlapping((flight.warmup_start, flight.end), (plan.break_start, after))


def test_a_groups_flights_run_back_to_back_on_one_panel(sample):
    _, plan = sample
    flights = sorted((f for f in plan.flights if f.group.name == "Intermediate Women"), key=lambda f: f.number)
    assert len({f.panel for f in flights}) == 1
    for earlier, later in zip(flights, flights[1:]):
        assert later.warmup_start == earlier.end


def test_panels_never_run_two_flights_at_once(sample):
    _, plan = sample
    for a in plan.flights:
        for b in plan.flights:
            if a is not b and a.panel == b.panel:
                assert not overlapping((a.warmup_start, a.end), (b.warmup_start, b.end))


def test_nobody_competes_in_two_places_at_once(sample):
    _, plan = sample
    busy = {}
    for flight in plan.flights:
        for entry in flight.entries:
            for key in entry.person_keys:
                busy.setdefault(key, []).append((flight.warmup_start, flight.end))
    for intervals in busy.values():
        for i, a in enumerate(intervals):
            for b in intervals[i + 1:]:
                assert not overlapping(a, b)


def test_disciplines_go_on_their_own_panels_and_elite_on_the_ultimate(sample):
    _, plan = sample
    for flight in plan.flights:
        expected = "DMT" if flight.group.discipline == "DMT" else "Trampoline"
        assert flight.panel.kind == expected
        if flight.group.level >= 5:
            assert flight.panel.ultimate


def with_venue(**venue):
    return Settings(venue=VenueSettings(**{"trampolines": 3, "ultimates": (1,), "dmt_panels": 1, **venue}),
                    flights=SAMPLE_SETTINGS.flights)


def test_every_trampoline_is_used_by_default():
    timetable, plan = plan_for(SAMPLE_ROWS, with_venue())
    assert plan.trampolines_used == 3
    assert plan.unused_trampolines == []
    assert {f.panel.number for f in plan.flights if f.panel.kind == "Trampoline"} == {1, 2, 3}


def test_with_four_trampolines_one_is_kept_for_free_bouncing():
    timetable, plan = plan_for(SAMPLE_ROWS, with_venue(trampolines=4))
    assert plan.trampolines_used == 3
    assert [p.name for p in plan.unused_trampolines] == ["Trampoline 4"]
    # Besides free bouncing for everyone at the end of the last day.
    free = [r for r in timetable_rows(timetable) if r["Activity"] == "Free bouncing" and r["Panel"] != "All panels"]
    # Trampoline 4 all day, and trampoline 3 while only the elites compete on trampoline 1 after lunch.
    assert sorted(r["Panel"] for r in free) == ["Trampoline 3", "Trampoline 4"]

    timetable, plan = plan_for(SAMPLE_ROWS, with_venue(trampolines=4, free_bouncing=False))
    assert plan.trampolines_used == 4 and plan.unused_trampolines == []


def test_the_free_bouncing_trampoline_is_used_when_the_day_needs_it():
    settings = Settings(venue=VenueSettings(trampolines=4, ultimates=(1,)),
                        days=(DaySettings(name="Friday", start="17:00", end="19:30", has_break=False),),
                        flights=FlightSettings(merge_small_flights=False))
    rows = (entrants("Novice Men", 15) + entrants("Novice Women", 15, start_id=100)
            + entrants("Intermediate Men", 15, start_id=200) + entrants("Intermediate Women", 15, start_id=300))
    timetable, plan = plan_for(rows, settings)
    assert not plan.unplaced
    assert plan.trampolines_used == 4
    assert any(issue == "No free bouncing" for issue, _ in timetable.notes)


def test_a_set_number_of_trampolines_can_be_used():
    _, plan = plan_for(SAMPLE_ROWS, with_venue(trampolines_to_use=2))
    assert plan.trampolines_used == 2
    assert [p.number for p in plan.unused_trampolines] == [3]


def test_fewest_uses_fewer_trampolines_but_keeps_the_preferred_time_when_it_can():
    every, = plan_for(SAMPLE_ROWS, with_venue())[1:]
    fewest, = plan_for(SAMPLE_ROWS, with_venue(trampolines_to_use="fewest"))[1:]
    assert fewest.trampolines_used < every.trampolines_used
    assert not fewest.below_preferred
    assert fewest.stretch * 2 >= 2.5


def test_with_the_preferred_time_at_the_minimum_fewest_packs_the_day_tightest():
    loose, = plan_for(SAMPLE_ROWS, with_venue(trampolines_to_use="fewest"))[1:]
    tight_settings = Settings(venue=with_venue(trampolines_to_use="fewest").venue,
                              flights=FlightSettings(merge_small_flights=False,
                                                     preferred_minutes_per_competitor=2))
    tight, = plan_for(SAMPLE_ROWS, tight_settings)[1:]
    assert tight.trampolines_used <= loose.trampolines_used


def test_finish_earliest_uses_the_minimum_time():
    settings = Settings(venue=with_venue().venue, flights=SAMPLE_SETTINGS.flights, judging=EARLIEST)
    earliest = plan_for(SAMPLE_ROWS, settings)[1]
    fewest = plan_for(SAMPLE_ROWS, with_venue())[1]
    assert earliest.stretch == 1.0
    assert earliest.last_end < fewest.last_end


def test_a_tight_day_is_reported():
    # 45 minutes of competing time: 15 warming up and 30 competing, so 2 minutes each.
    settings = Settings(venue=VenueSettings(trampolines=1, ultimates=()),
                        days=(DaySettings(name="Friday", start="17:00", end="19:30", has_break=False),))
    timetable, plan = plan_for(entrants("Novice Men", 15), settings)
    assert plan.below_preferred
    assert any(issue == "Tight day" for issue, _ in timetable.notes)


def test_spare_time_gives_more_time_and_higher_levels_a_little_more():
    settings = Settings()
    novice, = groups_for(entrants("Novice Men", 10))
    elite, = groups_for(entrants("Elite Men", 10))
    assert competing_minutes(novice, 10, 1.0, settings) == competing_minutes(elite, 10, 1.0, settings) == 20
    assert competing_minutes(novice, 10, 1.5, settings) == 30
    assert competing_minutes(elite, 10, 1.5, settings) == 35
    # Never more than max_flight_minutes, warm-up included: elites warm up for 20.
    assert competing_minutes(elite, 10, 2.0, settings) == 40


def test_a_day_with_no_break_has_none():
    settings = Settings(days=(DaySettings(name="Friday", start="17:00", end="21:00", has_break=False),))
    timetable, plan = plan_for(entrants("Novice Men", 6), settings)
    assert plan.break_start is None
    assert "Break" not in [row["Activity"] for row in timetable_rows(timetable)]


def test_what_does_not_fit_is_reported():
    settings = Settings(days=(DaySettings(name="Friday", start="17:00", end="19:30", has_break=False),),
                        venue=VenueSettings(trampolines=1, ultimates=()))
    rows = entrants("Novice Men", 15) + entrants("Elite Men", 15, start_id=100)
    timetable, plan = plan_for(rows, settings)
    assert [g.name for g in plan.unplaced] == ["Elite Men"]
    assert any(issue == "Didn't fit" for issue, _ in timetable.notes)
    assert "Not placed" in [row["Activity"] for row in timetable_rows(timetable)]


def test_two_day_competitions_put_trampoline_first_and_synchro_second():
    settings = Settings(days=(DaySettings(name="Saturday"), DaySettings(name="Sunday")))
    rows = entrants("Novice Men", 5) + [(100, "Ann Byrne & Cara Dunne", "DCU", "Synchro Level 1", "TRS", None, False, 1)]
    saturday, sunday = build_timetable(groups_for(rows, settings), settings).days
    assert [g.name for g in saturday.groups] == ["Novice Men"]
    assert [g.name for g in sunday.groups] == ["Synchro Level 1"]


def test_three_day_competitions_put_elite_on_the_second_day_and_fixed_classes_where_fixed():
    settings = Settings(days=(DaySettings(name="Friday", start="17:00", end="21:00", has_break=False),
                              DaySettings(name="Saturday"),
                              DaySettings(name="Sunday", classes=("Novice Women",))),
                        flights=FlightSettings(merge_small_flights=False))
    rows = (entrants("Novice Men", 5) + entrants("Novice Women", 5, start_id=50)
            + entrants("Elite Men", 5, start_id=100))
    friday, saturday, sunday = build_timetable(groups_for(rows, settings), settings).days
    assert [g.name for g in friday.groups] == ["Novice Men"]
    assert [g.name for g in saturday.groups] == ["Elite Men"]
    assert [g.name for g in sunday.groups] == ["Novice Women"]


def test_the_timetable_rows_include_the_day_wide_activities():
    settings = Settings(venue=VenueSettings(trampolines=1), timings=TimingSettings())
    rows = (entrants("Novice Men", 15) + entrants("Novice Women", 15, start_id=100)
            + entrants("Intermediate Men", 15, start_id=200) + entrants("Intermediate Women", 15, start_id=300))
    timetable, plan = plan_for(rows, settings)
    assert plan.break_start is not None
    activities = [row["Activity"] for row in timetable_rows(timetable)]
    assert activities[:2] == ["Set-up", "General warm-up"]
    assert activities[-2:] == ["Set-down", "Medal ceremony"]
    assert {"Break", "Warm-up after break", "Warm-up", "Competing"} <= set(activities)


def test_a_day_that_finishes_before_the_break_has_no_break():
    timetable, plan = plan_for(entrants("Novice Men", 6), Settings())
    assert plan.break_start is None
    assert "Break" not in [row["Activity"] for row in timetable_rows(timetable)]


def test_flights_get_the_preferred_time_and_spare_time_is_left_at_the_end():
    _, plan = plan_for(SAMPLE_ROWS, with_venue())
    assert plan.stretch == 1.25  # 2.5 minutes, not stretched to fill the day.
    assert not plan.below_preferred
    assert plan.last_end <= minutes_of("14:30")


def test_the_elite_walkout_comes_straight_after_the_break_and_leads_into_the_elites():
    timetable, plan = plan_for(SAMPLE_ROWS, with_venue())
    t = timetable.settings.timings
    assert plan.walkout_start == plan.break_start + t.break_minutes
    elite = sorted((f for f in plan.flights if f.group.level >= 5), key=lambda f: f.warmup_start)
    assert elite[0].warmup_start == plan.walkout_start + t.elite_walkout_minutes
    assert all(f.panel.ultimate for f in elite)
    # Elite Women, then Elite-Pro Women, on one panel.
    assert [f.group.name for f in elite] == ["Elite Women", "Elite-Pro Women"]
    rows = timetable_rows(timetable)
    walkout, = [r for r in rows if r["Activity"] == "Elite Walkout"]
    assert (walkout["Start"], walkout["End"], walkout["Panel"]) == ("13:00", "13:05", "All panels")
    # Only the elites compete after lunch, so there's no warm-up after the break for anyone else,
    # and trampoline 3, at least one away from the elites on trampoline 1, has free bouncing.
    assert "Warm-up after break" not in [r["Activity"] for r in rows]
    free = [(r["Start"], r["Panel"]) for r in rows if r["Activity"] == "Free bouncing" and r["Start"] == "13:05"]
    assert free == [("13:05", "Trampoline 3")]


def test_with_room_the_elites_compete_on_their_own():
    timetable, plan = plan_for(SAMPLE_ROWS, with_venue())
    others = [f for f in plan.flights if f.group.level < 5]
    assert all(f.end <= plan.break_start for f in others)
    assert not any(issue.startswith(("Elites", "Classes after")) for issue, _ in timetable.notes)


def test_without_room_other_classes_run_alongside_the_elites_rather_than_after_them():
    # Seven classes of 15 fill both trampolines before lunch, with one left over.
    settings = Settings(venue=VenueSettings(trampolines=2, ultimates=(1,)),
                        flights=FlightSettings(merge_small_flights=False))
    rows = (entrants("Novice Women", 15) + entrants("Novice Men", 15, start_id=100)
            + entrants("Intermediate Women", 15, start_id=200) + entrants("Intermediate Men", 15, start_id=300)
            + entrants("Intervanced Women", 15, start_id=400) + entrants("Intervanced Men", 15, start_id=600)
            + entrants("Advanced Women", 15, start_id=700) + entrants("Elite Women", 12, start_id=500)
            + entrants("Elite-Pro Women", 10, start_id=800))
    timetable, plan = plan_for(rows, settings)
    assert not plan.unplaced and plan.walkout_start is not None
    elite = [f for f in plan.flights if f.group.level >= 5]
    assert min(f.warmup_start for f in elite) == plan.walkout_start + settings.timings.elite_walkout_minutes
    afternoon = [f for f in plan.flights if f.group.level < 5 and f.warmup_start > plan.break_start]
    assert afternoon and all(f.end <= max(e.end for e in elite) for f in afternoon)
    issues = [issue for issue, _ in timetable.notes]
    assert "Elites not on their own" in issues and "Classes after the elites" not in issues


def test_a_day_with_no_break_has_no_walkout_and_says_so():
    settings = Settings(days=(DaySettings(name="Friday", start="17:00", end="21:00", has_break=False),))
    timetable, plan = plan_for(entrants("Elite Men", 6), settings)
    assert plan.walkout_start is None
    assert "Elite Walkout" not in [row["Activity"] for row in timetable_rows(timetable)]
    assert any(issue == "No Elite Walkout" for issue, _ in timetable.notes)


def test_the_walkout_can_be_turned_off():
    settings = Settings(venue=with_venue().venue, flights=SAMPLE_SETTINGS.flights,
                        timings=TimingSettings(elite_walkout_minutes=0))
    timetable, plan = plan_for(SAMPLE_ROWS, settings)
    assert plan.walkout_start is None
    assert "Elite Walkout" not in [row["Activity"] for row in timetable_rows(timetable)]
    assert not timetable.notes


def test_as_a_last_resort_other_classes_carry_on_after_the_elites_and_it_is_flagged():
    # One short elite class: the left-over class can't finish before it does.
    settings = Settings(venue=VenueSettings(trampolines=2, ultimates=(1,)),
                        flights=FlightSettings(merge_small_flights=False))
    rows = (entrants("Novice Women", 15) + entrants("Novice Men", 15, start_id=100)
            + entrants("Intermediate Women", 15, start_id=200) + entrants("Intermediate Men", 15, start_id=300)
            + entrants("Intervanced Women", 15, start_id=400) + entrants("Intervanced Men", 15, start_id=600)
            + entrants("Advanced Women", 15, start_id=700) + entrants("Elite Women", 12, start_id=500))
    timetable, plan = plan_for(rows, settings)
    assert not plan.unplaced and plan.walkout_start is not None
    assert [issue for issue, _ in timetable.notes] == ["Classes after the elites"]


def test_the_medal_ceremony_follows_set_down_on_the_last_day_only():
    settings = Settings(days=(DaySettings(name="Saturday"), DaySettings(name="Sunday")),
                        venue=VenueSettings(trampolines=1, dmt_panels=0, tumbling_panels=0),
                        timings=TimingSettings(setdown_minutes=20, medal_ceremony_minutes=45))
    timetable = build_timetable(groups_for(entrants("Novice Men", 10) + entrants("Elite Men", 5, start_id=100),
                                           settings), settings)
    saturday, sunday = timetable.days
    activities = {plan.day.name: [(row["Start"], row["End"], row["Activity"]) for row in timetable_rows(timetable)
                                  if row["Day"] == plan.day.name and row["Panel"] == "All panels"]
                  for plan in timetable.days}
    assert "Medal ceremony" not in [a for _, _, a in activities["Saturday"]]
    set_down, ceremony = activities["Sunday"][-2:]
    assert set_down[2] == "Set-down" and ceremony[2] == "Medal ceremony"
    assert set_down[1] == ceremony[0]
    assert minutes_of(ceremony[1]) - minutes_of(ceremony[0]) == 45
    assert minutes_of(set_down[1]) - minutes_of(set_down[0]) == 20
    # Only the last day keeps room for the ceremony at the end, and, by default, for set-down.
    assert competing_window(sunday.day, settings)[1] == minutes_of(sunday.day.end) - 65
    assert competing_window(saturday.day, settings)[1] == minutes_of(saturday.day.end)
