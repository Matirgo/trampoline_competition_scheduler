"""The medal count."""

import pandas as pd

from test_flight_groups import entrants, many_judges
from test_people import competitor_rows, judges
from trampoline_scheduler.flight_groups import build_flight_groups
from trampoline_scheduler.medals import count_medals, medal_rows, medal_totals
from trampoline_scheduler.people import build_people
from trampoline_scheduler.settings import Settings
from trampoline_scheduler.timetable import build_timetable


def medals_for(rows, **medal_rules):
    from trampoline_scheduler.settings import settings_from_data

    settings = settings_from_data({"medals": medal_rules}) if medal_rules else Settings()
    people, _ = build_people(competitor_rows(*rows), judges(*many_judges()), settings)
    timetable = build_timetable(build_flight_groups(people, settings), settings)
    return {m.class_name: m for m in count_medals(timetable, people)}


def guest(rows):
    return [row[:6] + (True,) + row[7:] for row in rows]


def synchro_pairs(class_name, count, start_id=1):
    return [(start_id + n, f"{class_name} A{n:02d} & {class_name} B{n:02d}", "DCU", class_name, "TRS",
             None, False, 1) for n in range(count)]


def test_a_class_of_three_or_more_gives_gold_silver_and_bronze():
    medals = medals_for(entrants("Novice Women", 9))["Novice Women"]
    assert (medals.count("Gold"), medals.count("Silver"), medals.count("Bronze")) == (1, 1, 1)
    assert medals.total == 3


def test_a_class_of_two_gives_gold_and_silver_and_a_class_of_one_gives_gold():
    medals = medals_for(entrants("Advanced Men", 2) + entrants("Elite Men", 1, start_id=50))
    assert (medals["Advanced Men"].places, medals["Elite Men"].places) == (2, 1)
    assert medals["Advanced Men"].count("Bronze") == 0
    assert medals["Elite Men"].count("Silver") == 0


def test_merged_classes_each_get_their_own_medals():
    medals = medals_for(entrants("Novice Men", 3) + entrants("Novice Women", 3, start_id=10)
                        + entrants("Intermediate Men", 3, start_id=20)
                        + entrants("Intermediate Women", 3, start_id=30))
    assert any(" + " in m.flight_group for m in medals.values())  # Some of them were merged.
    assert medal_totals(medals.values())["Total"] == 12


def test_guests_neither_count_nor_take_a_medal():
    medals = medals_for(entrants("Advanced Women", 2)
                        + guest([(9, "A Guest", "DCU", "Advanced Women", "TRI", None, False, 1)])
                        + guest(entrants("Elite Women", 1, start_id=20)))
    assert (medals["Advanced Women"].entries, medals["Advanced Women"].guests) == (3, 1)
    assert medals["Advanced Women"].places == 2
    assert medals["Elite Women"].total == 0


def test_every_synchro_place_needs_a_medal_for_each_gymnast():
    medals = medals_for(synchro_pairs("Synchro Level 1", 5) + synchro_pairs("Synchro Level 2", 2, start_id=20))
    assert medals["Synchro Level 1"].count("Gold") == 2
    assert medals["Synchro Level 1"].total == 6
    assert medals["Synchro Level 2"].total == 4


def test_the_sample_needs_a_row_for_every_class(pipeline_result):
    rows = pd.read_csv(pipeline_result.path("medals"), encoding="utf-8-sig")
    competitors = pd.read_csv(pipeline_result.path("flights"), encoding="utf-8-sig")
    assert sorted(rows["Class"]) == sorted(competitors["ClassName"].unique())
    assert rows["Total"].sum() == medal_totals(pipeline_result.medals)["Total"]
    assert rows.to_dict("records") == medal_rows(pipeline_result.medals)


def club_entrants(class_name, clubs, start_id=1):
    """One entry from each club, in order."""
    return [(start_id + n, f"{class_name} Competitor {n:02d}", club, class_name, "TRI", None, False, 1)
            for n, club in enumerate(clubs)]


def test_guests_can_be_given_medals_if_the_organisers_choose():
    rows = entrants("Novice Women", 2) + guest(entrants("Novice Women", 2, start_id=50))
    assert medals_for(rows)["Novice Women"].total == 2
    assert medals_for(rows, guests_get_medals=True)["Novice Women"].total == 3


def test_in_a_closed_competition_only_the_closed_clubs_can_medal():
    rows = club_entrants("Novice Women", ["DCU", "UCD", "Oxford", "Cambridge"])
    medals = medals_for(rows, competition="closed", closed_clubs=["DCU", "UCD"], ceremonies="closed")
    assert medals["Novice Women"].places == 2  # Only DCU and UCD can medal.
    assert medals["Novice Women"].count("Bronze") == 0


def test_two_ceremonies_per_class_can_double_the_medals():
    rows = club_entrants("Novice Women", ["DCU", "UCD", "TCD", "Oxford", "Cambridge"])
    both = medals_for(rows, competition="closed", closed_clubs=["DCU", "UCD", "TCD"], ceremonies="both")
    assert both["Novice Women"].total == 6 and both["Novice Women"].count("Gold") == 2
    # Fewer closed clubs, fewer closed medals.
    few = medals_for(rows, competition="closed", closed_clubs=["DCU"], ceremonies="both")
    assert few["Novice Women"].total == 4


def test_with_two_ceremonies_only_one_may_get_medals():
    rows = club_entrants("Novice Women", ["DCU", "UCD", "TCD", "Oxford"])
    rules = dict(competition="closed", closed_clubs=["DCU", "UCD"], ceremonies="both")
    assert medals_for(rows, **rules, medals_for="open")["Novice Women"].total == 3
    assert medals_for(rows, **rules, medals_for="closed")["Novice Women"].total == 2


def test_an_open_competition_ignores_the_closed_clubs():
    rows = club_entrants("Novice Women", ["DCU", "Oxford", "Cambridge"])
    assert medals_for(rows)["Novice Women"].total == 3
    rows_out = medal_rows(list(medals_for(rows).values()))
    assert "Closed Entries" not in rows_out[0]


def test_a_closed_competition_needs_its_clubs():
    import pytest

    from trampoline_scheduler.settings import SettingsError, settings_from_data

    with pytest.raises(SettingsError, match="needs closed_clubs"):
        settings_from_data({"medals": {"competition": "closed"}})


def test_a_synchro_pair_with_a_guest_in_it_is_a_guest():
    # Ann is a guest in her individual entry, but TrampOnline didn't mark the synchro row.
    rows = ([(1, "Ann Byrne", "DCU", "Novice Women", "TRI", None, True, 1)]
            + [(2, "Ann Byrne & Cara Dunne", "DCU", "Synchro Level 1", "TRS", None, False, 1)]
            + synchro_pairs("Synchro Level 1", 1, start_id=10))
    medals = medals_for(rows)["Synchro Level 1"]
    assert medals.guests == 1
    assert medals.places == 1  # Only the other pair can medal.
