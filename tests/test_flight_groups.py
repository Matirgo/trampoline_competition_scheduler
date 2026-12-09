"""Merging small flights into flight groups."""

import pytest

from test_people import competitor_rows, judge_row, judges
from trampoline_scheduler.flight_groups import build_flight_groups, flight_table
from trampoline_scheduler.people import build_people
from trampoline_scheduler.settings import DaySettings, FlightSettings, Settings

# Qualified for every role at every level, so judging never blocks a merge.
EVERYTHING = {
    "judge_form": "Uber / Pro-Elite / 1", "judge_difficulty": "Uber / Pro-Elite / 1",
    "judge_chair": "Uber / Pro-Elite / 1", "judge_synchro": "Yes", "judge_hd": "Yes",
    "judge_dmt": "Yes", "judge_tum": "Yes", "recorder": "Yes - Either", "marshal": "Yes",
}


def many_judges(count=12, **overrides):
    return [judge_row(100 + n, f"Judge {n}", "Panel Club", **{**EVERYTHING, **overrides}) for n in range(count)]


def entrants(class_name, count, discipline="TRI", start_id=1):
    return [(start_id + n, f"{class_name} Competitor {n:02d}", "DCU", class_name, discipline, None, False, 1)
            for n in range(count)]


def groups_for(rows, settings=None, judge_rows=None):
    settings = settings or Settings()
    people, _ = build_people(competitor_rows(*rows), judges(*(judge_rows or many_judges())), settings)
    return build_flight_groups(people, settings)


def names(groups):
    return [g.name for g in groups]


def test_both_genders_of_a_level_are_merged_first():
    groups = groups_for(entrants("Advanced Men", 3) + entrants("Advanced Women", 4, start_id=10)
                        + entrants("Intervanced Women", 6, start_id=20))  # 13 together: too many.
    assert names(groups) == ["Intervanced Women", "Advanced Men + Advanced Women"]
    merged = groups[1]
    assert merged.is_merged and merged.entry_count == 7 and len(merged.flights) == 1


def test_adjacent_levels_are_merged_when_they_fit():
    groups = groups_for(entrants("DMT Level 1", 3, "DMT") + entrants("DMT Level 2", 4, "DMT", 10)
                        + entrants("DMT Level 3", 2, "DMT", 20))
    # Levels 1+2 (7) and 2+3 (6) both fit: the fuller flight wins, and level 3
    # can't join because a flight has at most two levels.
    assert names(groups) == ["DMT Level 1 + DMT Level 2", "DMT Level 3"]


def test_levels_more_than_one_apart_are_not_merged():
    groups = groups_for(entrants("Novice Men", 3) + entrants("Intervanced Men", 3, start_id=10))
    assert names(groups) == ["Novice Men", "Intervanced Men"]


def test_a_merge_must_stay_within_the_flight_cap():
    rows = entrants("Elite Men", 7) + entrants("Elite Women", 6, start_id=10)
    assert names(groups_for(rows)) == ["Elite Men", "Elite Women"]
    bigger_cap = Settings(flights=FlightSettings(max_flight_size=13))
    assert names(groups_for(rows, bigger_cap)) == ["Elite Men + Elite Women"]


def test_classes_split_into_several_flights_are_never_merged():
    rows = entrants("Novice Women", 16) + entrants("Novice Men", 2, start_id=50)
    groups = groups_for(rows)
    assert sorted(names(groups)) == ["Novice Men", "Novice Women"]


def test_merging_can_be_turned_off():
    rows = entrants("Advanced Men", 3) + entrants("Advanced Women", 4, start_id=10)
    off = Settings(flights=FlightSettings(merge_small_flights=False))
    assert names(groups_for(rows, off)) == ["Advanced Men", "Advanced Women"]


def test_classes_without_a_level_are_not_merged():
    rows = entrants("Disability (any category)", 2) + entrants("Elite-Pro Men", 2, start_id=10)
    assert sorted(names(groups_for(rows))) == ["Disability (any category)", "Elite-Pro Men"]


def test_classes_fixed_to_different_days_are_not_merged():
    rows = entrants("Advanced Men", 3) + entrants("Advanced Women", 4, start_id=10)
    settings = Settings(days=(DaySettings(name="Saturday", classes=("Advanced Men",)),
                              DaySettings(name="Sunday", classes=("Advanced Women",))))
    groups = groups_for(rows, settings)
    assert names(groups) == ["Advanced Men", "Advanced Women"]
    assert [g.day for g in groups] == ["Saturday", "Sunday"]


def test_a_merge_that_would_leave_a_role_short_is_not_made():
    # Only one judge can be DD at Elite-Pro, and they compete in Elite-Pro Women,
    # so Elite-Pro Men and Women can't be judged as one flight.
    rows = entrants("Elite-Pro Men", 2) + [(10, "Ena Walsh", "UL", "Elite-Pro Women", "TRI", None, False, 1)]
    judge_rows = many_judges(judge_difficulty="Elite / 2") + [
        judge_row(200, "Ena Walsh", "UL", **EVERYTHING)]
    assert names(groups_for(rows, judge_rows=judge_rows)) == ["Elite-Pro Men", "Elite-Pro Women"]
    assert names(groups_for(rows)) == ["Elite-Pro Men + Elite-Pro Women"]


def test_a_merged_flight_needs_judges_and_a_panel_for_its_highest_level():
    rows = entrants("Elite Men", 3) + entrants("Elite-Pro Men", 2, start_id=10)
    group, = groups_for(rows)
    assert group.judge_level == 6
    assert group.levels == [5, 6]


def test_the_flight_table_has_one_row_per_flight():
    rows = entrants("Novice Women", 16) + entrants("Novice Men", 2, start_id=50)
    table = flight_table(groups_for(rows))
    assert [(r["Flight Group"], r["Flight"], r["Competitors"]) for r in table] == [
        ("Novice Men", 1, 2), ("Novice Women", 1, 8), ("Novice Women", 2, 8)]


@pytest.mark.parametrize("pair", ["Ann Byrne & Cara Dunne"])
def test_a_synchro_pair_is_one_entry_with_both_names(pair):
    group, = groups_for([(1, pair, "DCU", "Synchro Level 1", "TRS", None, False, 1)])
    entry, = group.entries
    assert entry.names == ("Ann Byrne", "Cara Dunne")
    assert len(group.competitors) == 2


def test_classes_and_disciplines_can_be_kept_separate():
    rows = (entrants("Advanced Men", 3) + entrants("Advanced Women", 4, start_id=10)
            + entrants("DMT Level 1", 3, "DMT", 20) + entrants("DMT Level 2", 3, "DMT", 30))
    assert names(groups_for(rows)) == ["Advanced Men + Advanced Women", "DMT Level 1 + DMT Level 2"]
    settings = Settings(flights=FlightSettings(keep_separate=("Advanced Women", "DMT")))
    assert names(groups_for(rows, settings)) == ["Advanced Men", "Advanced Women", "DMT Level 1", "DMT Level 2"]
