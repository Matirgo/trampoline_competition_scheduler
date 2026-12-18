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


def test_dates_and_jobs_outside_competition_time_are_shown(tmp_path):
    from dataclasses import replace

    from trampoline_scheduler.timetable import timetable_rows

    friday = DaySettings(name="Friday", start="17:00", end="21:00", has_break=False, setup="before",
                         setdown=True, setdown_kind="partial",
                         setdown_label="Clear the warm-up area", setdown_when="after", date="2027-03-12")
    sunday = DaySettings(name="Sunday", end="17:00", setup="during", setup_minutes=45, date="2027-03-14")
    saturday_move = DaySettings(name="Saturday", setdown=True, setdown_kind="move", setdown_minutes=20)
    settings = Settings(days=(friday, sunday), venue=VenueSettings(trampolines=2, ultimates=(1,), dmt_panels=1,
                                                                   tumbling_panels=0))
    people, _ = build_people(competitor_rows(*ROWS), judges(*many_judges(30)), settings)
    timetable = build_timetable(build_flight_groups(people, settings), settings)
    path = tmp_path / "workbook.xlsx"
    write_competition_workbook(path, timetable, assign_judges(timetable, people), count_medals(timetable, people))

    text = [str(c.value) for row in load_workbook(path)["Timetable"].iter_rows() for c in row if c.value]
    assert any(t.startswith("Friday 12 March 2027 (") for t in text)
    assert any(t.startswith("Sunday 14 March 2027 (") for t in text)
    assert "Set-up done before Friday" in text
    assert "Clear the warm-up area after Friday, once competing is over" in text
    assert any(t.startswith("Set-Up: 09:00 - 09:45") for t in text)

    rows = timetable_rows(timetable)
    assert rows[0]["Date"] == "2027-03-12" and rows[0]["Activity"] == "Set-up done before Friday"
    assert {r["Date"] for r in rows} == {"2027-03-12", "2027-03-14"}

    # An end-of-day job on the day is drawn in the organisers' wording.
    settings = replace(settings, days=(saturday_move, DaySettings(name="Sunday", end="17:00")))
    timetable = build_timetable(build_flight_groups(people, settings), settings)
    write_competition_workbook(path, timetable, assign_judges(timetable, people), count_medals(timetable, people))
    text = [str(c.value) for row in load_workbook(path)["Timetable"].iter_rows() for c in row if c.value]
    assert any(t.startswith("Move trampolines: ") for t in text)


def test_only_a_one_day_timetable_pins_its_panel_headings(tmp_path):
    from openpyxl import load_workbook

    sunday = DaySettings(name="Sunday", end="17:00", classes=("Elite Men",))
    for days, pinned in (((SATURDAY,), True), ((SATURDAY, sunday), False)):
        settings = Settings(days=days, venue=VenueSettings(trampolines=2, ultimates=(1,), dmt_panels=1,
                                                           tumbling_panels=0))
        people, _ = build_people(competitor_rows(*ROWS), judges(*many_judges(30)), settings)
        timetable = build_timetable(build_flight_groups(people, settings), settings)
        path = tmp_path / "workbook.xlsx"
        write_competition_workbook(path, timetable, assign_judges(timetable, people))
        assert all(p.flights for p in timetable.days)
        assert (load_workbook(path)["Timetable"].freeze_panes is not None) == pinned


def test_with_two_days_each_day_also_has_its_own_pinned_sheet(tmp_path):
    from openpyxl import load_workbook

    sunday = DaySettings(name="Sunday", end="17:00", classes=("Elite Men",))
    settings = Settings(days=(SATURDAY, sunday), venue=VenueSettings(trampolines=2, ultimates=(1,), dmt_panels=1,
                                                                     tumbling_panels=0))
    people, _ = build_people(competitor_rows(*ROWS), judges(*many_judges(30)), settings)
    timetable = build_timetable(build_flight_groups(people, settings), settings)
    path = tmp_path / "workbook.xlsx"
    write_competition_workbook(path, timetable, assign_judges(timetable, people))
    workbook = load_workbook(path)
    assert workbook.sheetnames[:4] == ["Timetable", "Timetable - Saturday", "Timetable - Sunday", "Judges"]

    def text(name):
        return [str(c.value) for row in workbook[name].iter_rows() for c in row if c.value]

    full, saturday, sunday_sheet = text("Timetable"), text("Timetable - Saturday"), text("Timetable - Sunday")
    assert any(t.startswith("Saturday (") for t in full) and any(t.startswith("Sunday (") for t in full)
    assert any(t.startswith("Saturday (") for t in saturday) and not any(t.startswith("Sunday (") for t in saturday)
    assert any(t.startswith("Sunday (") for t in sunday_sheet) and not any(t.startswith("Saturday (") for t in sunday_sheet)
    assert any("Elite Men" in t for t in sunday_sheet) and not any("Elite Men" in t for t in saturday)
    # The full timetable isn't pinned; each day's own sheet is.
    assert workbook["Timetable"].freeze_panes is None
    assert workbook["Timetable - Saturday"].freeze_panes and workbook["Timetable - Sunday"].freeze_panes


def test_one_day_has_just_the_one_timetable_sheet(tmp_path):
    from openpyxl import load_workbook

    settings = Settings(days=(SATURDAY,), venue=VenueSettings(trampolines=2, ultimates=(1,), dmt_panels=1,
                                                              tumbling_panels=0))
    people, _ = build_people(competitor_rows(*ROWS), judges(*many_judges(30)), settings)
    timetable = build_timetable(build_flight_groups(people, settings), settings)
    path = tmp_path / "workbook.xlsx"
    write_competition_workbook(path, timetable, assign_judges(timetable, people))
    assert [n for n in load_workbook(path).sheetnames if n.startswith("Timetable")] == ["Timetable"]
