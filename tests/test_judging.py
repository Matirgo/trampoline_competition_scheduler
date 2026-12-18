"""Filling the judging panels."""

import pytest

from test_flight_groups import EVERYTHING, entrants
from test_people import competitor_rows, judge_row, judges
from trampoline_scheduler.flight_groups import build_flight_groups
from trampoline_scheduler.judging import (
    _DayJudging, _has_break, assign_judges, day_rater, day_staffing, judge_rows, judging_penalty, load_preferences, panel_rows,
)
from trampoline_scheduler.people import build_people, person_key
from trampoline_scheduler.settings import (
    DaySettings, FlightSettings, JudgingSettings, Settings, VenueSettings,
)
from trampoline_scheduler.timetable import build_timetable

# A small panel, so tests need few judges: 1 CJP, 1 DD, 1 Execution and nothing else.
SMALL_PANEL = {"cjp": 1, "dd": 1, "execution": 1, "hd": 0, "time_of_flight": 0, "desync": 0,
               "marshal": 0, "manual_scorekeeper": 0, "digital_scorekeeper": 0}


def small_settings(trampolines=1, **judging):
    return Settings(
        venue=VenueSettings(trampolines=trampolines, ultimates=()),
        flights=FlightSettings(merge_small_flights=False),
        judging=JudgingSettings(panels={d: dict(SMALL_PANEL) for d in ("TRI", "TRS", "DMT", "TUM")}, **judging),
    )


def judge(n, name=None, club="Panel Club", **overrides):
    return judge_row(100 + n, name or f"Judge {n}", club, **{**EVERYTHING, **overrides})


def run(rows, judge_rows_, settings, preferences=None, rate=False):
    people, _ = build_people(competitor_rows(*rows), judges(*judge_rows_), settings)
    groups = build_flight_groups(people, settings)
    timetable = build_timetable(groups, settings, rate=day_rater(people, settings, preferences) if rate else None)
    return assign_judges(timetable, people, preferences), timetable, people


def on_panel(plan, group_name):
    return {p.role: p for p in plan.places if p.group.name == group_name}


def test_every_place_is_filled_by_a_qualified_judge():
    plan, _, _ = run(entrants("Novice Men", 5), [judge(n) for n in range(3)], small_settings())
    assert not plan.unfilled and not plan.flagged
    assert sorted(p.role for p in plan.places) == ["cjp", "dd", "execution"]
    assert len({p.judge.key for p in plan.places}) == 3


def test_nobody_judges_their_own_class():
    rows = entrants("Novice Men", 5) + [(50, "Ann Byrne", "DCU", "Novice Men", "TRI", None, False, 1)]
    judge_rows_ = [judge(0, "Ann Byrne", "DCU")] + [judge(n) for n in range(1, 4)]
    plan, _, _ = run(rows, judge_rows_, small_settings())
    assert "Ann Byrne" not in {p.judge.name for p in plan.places}


def test_a_class_keeps_the_same_judges_for_all_its_flights():
    plan, timetable, _ = run(entrants("Novice Men", 30), [judge(n) for n in range(3)], small_settings())
    flights = timetable.days[0].flights
    assert len(flights) == 3
    places = plan.places
    assert len(places) == 3  # One place per role, covering all three flights.
    for place in places:
        assert place.start == min(f.start for f in flights) - 5  # Judges assemble 5 minutes before.
        assert place.end == max(f.end for f in flights)


def test_nobody_judges_two_panels_at_once_or_while_competing():
    rows = (entrants("Novice Men", 8) + entrants("Novice Women", 8, start_id=50)
            + [(90, "Ann Byrne", "DCU", "Intermediate Women", "TRI", None, False, 1)])
    judge_rows_ = [judge(0, "Ann Byrne", "DCU")] + [judge(n) for n in range(1, 12)]
    plan, timetable, people = run(rows, judge_rows_, small_settings(trampolines=3))
    assert not plan.unfilled
    ann = person_key("Ann Byrne", "DCU")
    competing = [(f.warmup_start, f.end) for f in timetable.days[0].flights
                 for e in f.entries if ann in e.person_keys]
    by_judge = {}
    for place in plan.places:
        by_judge.setdefault(place.judge.key, []).append((place.start, place.end))
    for key, times in by_judge.items():
        times = times + (competing if key == ann else [])
        for i, a in enumerate(times):
            for b in times[i + 1:]:
                assert not (a[0] < b[1] and b[0] < a[1])


def test_judges_not_available_that_day_are_not_used():
    judge_rows_ = [judge(0, judge_availability="Sunday only")] + [judge(n) for n in range(1, 4)]
    plan, _, _ = run(entrants("Novice Men", 5), judge_rows_, small_settings())
    assert "Judge 0" not in {p.judge.name for p in plan.places}


def test_a_judge_below_the_level_needed_is_used_only_when_nobody_else_can_and_is_flagged():
    elite_cjp_only = {"judge_chair": "Elite / 2", "judge_difficulty": "Elite / 2", "judge_form": "Advanced / 3"}
    judge_rows_ = [judge(0, **elite_cjp_only), judge(1, **elite_cjp_only), judge(2, **elite_cjp_only)]
    plan, _, _ = run(entrants("Elite Men", 5), judge_rows_, small_settings())
    places = on_panel(plan, "Elite Men")
    assert places["cjp"].levels_below == 0 and places["dd"].levels_below == 0
    assert places["execution"].levels_below == 1
    assert "1 level below Elite" in places["execution"].note
    assert any(issue == "Check this judge" for issue, _ in plan.notes)


def test_cjp_is_kept_qualified_before_execution():
    # Only one judge is a qualified Elite CJP and also the only qualified Elite
    # Execution judge. They go to CJP, and Execution gets the judge below.
    judge_rows_ = [
        judge(0, judge_chair="Elite / 2", judge_form="Elite / 2", judge_difficulty="No"),
        judge(1, judge_chair="No", judge_form="No", judge_difficulty="Elite / 2"),
        judge(2, judge_chair="No", judge_form="Advanced / 3", judge_difficulty="No"),
    ]
    plan, _, _ = run(entrants("Elite Men", 5), judge_rows_, small_settings())
    places = on_panel(plan, "Elite Men")
    assert places["cjp"].judge.name == "Judge 0"
    assert places["execution"].judge.name == "Judge 2" and places["execution"].levels_below == 1


def test_a_place_nobody_can_take_is_left_empty_and_reported():
    plan, _, _ = run(entrants("Novice Men", 5), [judge(0), judge(1)], small_settings())
    assert len(plan.unfilled) == 1
    assert any(issue == "Place not filled" for issue, _ in plan.notes)
    assert "Nobody available" in [row["Note"] for row in panel_rows(plan)]


def test_fewest_judges_reuses_judges_and_finish_earliest_spreads_them():
    rows = [r for c in ("Novice Men", "Novice Women", "Intermediate Men", "Intermediate Women")
            for r in entrants(c, 5, start_id=100 * len(c))]
    judge_rows_ = [judge(n) for n in range(12)]
    fewest, _, _ = run(rows, judge_rows_, small_settings(judge_breaks=False))
    spread, _, _ = run(rows, judge_rows_, small_settings(judge_breaks=False, goal="finish_earliest"))
    assert len({p.judge.key for p in fewest.places}) == 3
    assert len({p.judge.key for p in spread.places}) > 3


def test_judges_get_a_break_unless_they_are_happy_to_judge_all_day():
    rows = [r for c in ("Novice Men", "Novice Women", "Intermediate Men", "Intermediate Women")
            for r in entrants(c, 10, start_id=100 * len(c))]
    judge_rows_ = [judge(n) for n in range(12)]
    plan, timetable, _ = run(rows, judge_rows_, small_settings())
    assert all(row["Has a Break"] == "Yes" for row in judge_rows(plan, timetable))



@pytest.mark.parametrize("busy, expected", [
    ([(600, 700)], True),                 # Busy under two hours: no break needed.
    ([(600, 720), (720, 840)], False),    # Busy all morning with no time off.
    ([(600, 720), (750, 840)], True),     # 30 minutes off between panels.
    ([(600, 720), (740, 840)], False),    # Only 20 minutes off.
])
def test_a_break_is_thirty_minutes_off_once_busy_for_two_hours(busy, expected):
    assert _has_break(busy, [(600, 840)], 30) is expected


def test_a_judge_happy_to_judge_all_day_needs_no_break():
    settings = small_settings()
    people, _ = build_people(competitor_rows(*entrants("Novice Men", 5)), judges(judge(0)), settings)
    timetable = build_timetable(build_flight_groups(people, settings), settings)
    person = people[person_key("Judge 0", "Panel Club")]
    day_plan = timetable.days[0]
    plain = _DayJudging(day_plan, people, settings, {})
    happy = _DayJudging(day_plan, people, settings, {person.key: {"pref_all_day": True}})
    whole_day = (0, 24 * 60)
    assert not plain.keeps_break(person, *whole_day)
    assert happy.keeps_break(person, *whole_day)


def test_organiser_preferences_are_followed():
    judge_rows_ = [judge(n) for n in range(6)]
    prefs = {person_key("Judge 5", "Panel Club"): {"pref_judge_chair": "prefer"},
             person_key("Judge 0", "Panel Club"): {"pref_judge_difficulty": "last_resort",
                                                   "pref_judge_form": "last_resort",
                                                   "pref_judge_chair": "last_resort"}}
    plan, _, _ = run(entrants("Novice Men", 5), judge_rows_, small_settings(), prefs)
    places = on_panel(plan, "Novice Men")
    assert places["cjp"].judge.name == "Judge 5"
    assert "Judge 0" not in {p.judge.name for p in plan.places}


def test_competitors_who_judge_later_go_first_in_their_flight():
    rows = (entrants("Novice Men", 5)
            + [(90, "Zoe Zane", "DCU", "Novice Men", "TRI", None, False, 1)]
            + entrants("Elite Men", 5, start_id=200))
    judge_rows_ = [judge(0, "Zoe Zane", "DCU")] + [judge(n) for n in range(1, 4)]
    plan, timetable, _ = run(rows, judge_rows_, small_settings())
    novice = next(f for f in timetable.days[0].flights if f.group.name == "Novice Men")
    zoe_judges = [p for p in plan.places if p.judge.name == "Zoe Zane"]
    if zoe_judges:  # Zoe judges Elite Men after competing, so she goes first.
        assert novice.entries[0].name == "Zoe Zane"


def test_the_judges_file_has_one_row_per_judge_per_day():
    settings = Settings(
        venue=small_settings().venue, flights=small_settings().flights, judging=small_settings().judging,
        days=(DaySettings(name="Saturday"), DaySettings(name="Sunday")))
    rows = entrants("Novice Men", 5) + [(90, "Ann Byrne & Cara Dunne", "DCU", "Synchro Level 1", "TRS",
                                         None, False, 1)]
    plan, timetable, _ = run(rows, [judge(n) for n in range(3)], settings)
    rows = judge_rows(plan, timetable)
    assert sorted({r["Day"] for r in rows}) == ["Saturday", "Sunday"]
    assert len(rows) == 6
    assert len(plan.judges_on("Saturday")) == 3


def test_judging_is_used_to_choose_between_timetables():
    rows = (entrants("Elite Men", 5) + entrants("Elite Women", 5, start_id=100)
            + entrants("Novice Men", 5, start_id=200) + entrants("Novice Women", 5, start_id=300))
    elite = {"judge_chair": "Elite / 2", "judge_difficulty": "Elite / 2", "judge_form": "Elite / 2"}
    novice = {"judge_chair": "Novice / 6", "judge_difficulty": "Novice / 6", "judge_form": "Novice / 6"}
    judge_rows_ = [judge(n, **elite) for n in range(3)] + [judge(n, **novice) for n in range(3, 9)]
    settings = small_settings(trampolines=2, judge_breaks=False)
    blind, _, _ = run(rows, judge_rows_, settings)
    rated, _, _ = run(rows, judge_rows_, settings, rate=True)
    assert judging_penalty(rated.places, settings) <= judging_penalty(blind.places, settings)
    assert not rated.unfilled


@pytest.mark.parametrize("cell, value", [("Prefer", "prefer"), ("Never", "never"), ("1", "prefer"),
                                         ("0", "last_resort"), ("yes", "prefer"), ("Normal", None), ("", None),
                                         ("maybe", None)])
def test_preferences_are_read_from_a_csv(tmp_path, cell, value):
    path = tmp_path / "prefs.csv"
    path.write_text(f"Name,Club,pref_judge_chair,other\nAnn Byrne,DCU,{cell},x\n", encoding="utf-8")
    prefs = load_preferences(path)
    if value is None:
        assert prefs == {}
    else:
        assert prefs == {person_key("Ann Byrne", "DCU"): {"pref_judge_chair": value}}


def test_a_missing_preferences_file_means_no_preferences(tmp_path):
    assert load_preferences(tmp_path / "missing.csv") == {}
    assert load_preferences(None) == {}


def staffed_run(rows, judge_rows_, settings):
    people, _ = build_people(competitor_rows(*rows), judges(*judge_rows_), settings)
    groups = build_flight_groups(people, settings)
    timetable = build_timetable(groups, settings, staffing=day_staffing(people, settings))
    return assign_judges(timetable, people), timetable


def test_flights_wait_for_judges_rather_than_run_short():
    # Three judges staff one small panel. Two trampolines are free, but the
    # second class waits until the first is done, so nothing is left empty.
    rows = entrants("Novice Men", 8) + entrants("Novice Women", 8, start_id=50)
    plan, timetable = staffed_run(rows, [judge(n) for n in range(3)], small_settings(trampolines=2))
    first, second = sorted(timetable.days[0].flights, key=lambda f: f.start)
    assert second.start - 5 >= first.end
    assert not plan.unfilled

    # Without the check, both start at once and three places are empty.
    people, _ = build_people(competitor_rows(*rows), judges(*[judge(n) for n in range(3)]), small_settings(2))
    timetable = build_timetable(build_flight_groups(people, small_settings(2)), small_settings(2))
    assert len(assign_judges(timetable, people).unfilled) == 3


def test_with_enough_judges_flights_still_run_at_once():
    rows = entrants("Novice Men", 8) + entrants("Novice Women", 8, start_id=50)
    plan, timetable = staffed_run(rows, [judge(n) for n in range(6)], small_settings(trampolines=2))
    first, second = timetable.days[0].flights
    assert first.start == second.start
    assert not plan.unfilled


def test_a_shortage_a_class_has_on_its_own_does_not_hold_it_back():
    # Nobody can judge Advanced, so Advanced Men can't be fully staffed
    # anywhere. It still runs alongside Novice Men rather than waiting.
    rows = entrants("Novice Men", 8) + entrants("Advanced Men", 8, start_id=50)
    novice = {"judge_chair": "Novice / 6", "judge_difficulty": "Novice / 6", "judge_form": "Novice / 6"}
    plan, timetable = staffed_run(rows, [judge(n, **novice) for n in range(6)], small_settings(trampolines=2))
    first, second = timetable.days[0].flights
    assert first.start == second.start
    assert not plan.unfilled
    assert {p.levels_below for p in plan.places if p.group.name == "Advanced Men"} == {3}


def test_judges_below_the_level_needed_can_be_ruled_out():
    from dataclasses import replace

    elite = {"judge_chair": "Elite / 2", "judge_difficulty": "Elite / 2", "judge_form": "Elite / 2"}
    judge_rows_ = ([judge(n, **elite) for n in range(2)]
                   + [judge(2, judge_chair="Advanced / 3", judge_difficulty="Advanced / 3", judge_form="Advanced / 3")])
    allowed, _, _ = run(entrants("Elite Men", 5), judge_rows_, small_settings())
    assert not allowed.unfilled and any(p.levels_below for p in allowed.places)
    settings = small_settings()
    settings = replace(settings, judging=replace(settings.judging, allow_below_level=False))
    only_qualified, _, _ = run(entrants("Elite Men", 5), judge_rows_, settings)
    assert len(only_qualified.unfilled) == 1 and not any(p.levels_below for p in only_qualified.places)


def test_with_only_qualified_judges_the_organisers_see_what_allowing_others_would_give():
    from trampoline_scheduler.settings import read_settings_data, settings_from_data
    from trampoline_scheduler.pipeline import run as run_pipeline

    data = read_settings_data()
    data.setdefault("judging", {})["allow_below_level"] = False
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        result = run_pipeline("data", folder, settings=settings_from_data(data))
    [summary] = [d for issue, d in result.timetable.notes if issue == "Judges below their level"]
    assert summary.startswith("Only judges at the level needed: ") and "Allowing judges below it: " in summary
    assert not any(p.levels_below for p in result.judging.places)
