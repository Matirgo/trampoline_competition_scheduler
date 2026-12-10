"""The Timetable sheet is drawn without overlapping blocks, however the competition is set up."""

import pytest
from openpyxl import load_workbook

from test_flight_groups import entrants, many_judges
from test_people import competitor_rows, judges
from trampoline_scheduler.flight_groups import build_flight_groups
from trampoline_scheduler.judging import assign_judges
from trampoline_scheduler.medals import count_medals
from trampoline_scheduler.people import build_people
from trampoline_scheduler.settings import DaySettings, Settings, VenueSettings
from trampoline_scheduler.timetable import build_timetable
from trampoline_scheduler.workbook import _gaps, write_competition_workbook

ROWS = (entrants("Novice Men", 14) + entrants("Novice Women", 14, start_id=100)
        + entrants("Intermediate Women", 20, start_id=200) + entrants("Elite Men", 6, start_id=300)
        + entrants("DMT Level 2", 6, discipline="DMT", start_id=400))

SATURDAY, SUNDAY = DaySettings(name="Saturday"), DaySettings(name="Sunday", end="17:00")
FRIDAY = DaySettings(name="Friday", start="17:00", end="21:00", has_break=False)


@pytest.mark.parametrize("days", [
    (SATURDAY, SUNDAY),
    (FRIDAY, SATURDAY, SUNDAY),
    (DaySettings(name="Saturday", setdown=True, setdown_minutes=5), SUNDAY),
], ids=["two days", "three days", "set down between days"])
@pytest.mark.parametrize("trampolines", [2, 4], ids=["no spare trampoline", "a free bouncing trampoline"])
def test_the_workbook_is_written_for_any_shape_of_competition(tmp_path, days, trampolines):
    settings = Settings(days=days, venue=VenueSettings(trampolines=trampolines, ultimates=(1,), dmt_panels=1,
                                                       tumbling_panels=0))
    people, _ = build_people(competitor_rows(*ROWS), judges(*many_judges(30)), settings)
    timetable = build_timetable(build_flight_groups(people, settings), settings)
    path = tmp_path / "workbook.xlsx"
    write_competition_workbook(path, timetable, assign_judges(timetable, people), count_medals(timetable, people))

    sheet = load_workbook(path)["Timetable"]
    # Each day's title bar is above everything drawn for that day, and below
    # everything drawn for the day before.
    titles = [cell.row for cell in sheet["B"] if str(cell.value or "").startswith(tuple(d.name for d in days))]
    blocks = [r for r in sheet.merged_cells.ranges if r.min_row not in titles and r.min_row > titles[0]]
    for earlier, later in zip(titles, titles[1:]):
        assert all(r.max_row < later for r in blocks if r.min_row < later)


def test_gaps_are_the_time_not_covered():
    assert _gaps(600, 900, [(700, 760)]) == [(600, 700), (760, 900)]
    assert _gaps(600, 900, [(500, 650), (640, 700), (880, 950)]) == [(700, 880)]
    assert _gaps(600, 900, []) == [(600, 900)]
    assert _gaps(600, 900, [(500, 1000)]) == []
