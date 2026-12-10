"""The medal count."""

import pandas as pd

from test_flight_groups import entrants, many_judges
from test_people import competitor_rows, judges
from trampoline_scheduler.flight_groups import build_flight_groups
from trampoline_scheduler.medals import count_medals, medal_rows, medal_totals
from trampoline_scheduler.people import build_people
from trampoline_scheduler.settings import Settings
from trampoline_scheduler.timetable import build_timetable


def medals_for(rows):
    settings = Settings()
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
