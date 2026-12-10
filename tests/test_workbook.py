"""The competition workbook."""

from openpyxl import load_workbook

from conftest import COMMITTED_OUTPUTS
from trampoline_scheduler.pipeline import OUTPUT_FILES
from trampoline_scheduler.workbook import _sort_name


def sheet_text(sheet):
    return [str(cell.value) for row in sheet.iter_rows() for cell in row if cell.value is not None]


def test_the_sheets_are_timetable_judges_competitors_then_medals(pipeline_result):
    workbook = load_workbook(pipeline_result.path("competition_workbook"))
    assert workbook.sheetnames == ["Timetable", "Judges", "Competitors", "Medals"]


def test_the_timetable_shows_every_flight_and_the_day_wide_activities(pipeline_result):
    text = " ".join(sheet_text(load_workbook(pipeline_result.path("competition_workbook"))["Timetable"]))
    for flight in pipeline_result.timetable.days[0].flights:
        assert flight.group.name in text
    for activity in ("Set-up", "General Warm-Up", "Lunch Break", "ELITE WALKOUT", "Warm-Up After Lunch",
                     "Set-down", "MEDAL CEREMONY"):
        assert activity in text


def test_the_judges_sheet_shows_the_lunch_count_and_what_to_check(pipeline_result):
    text = sheet_text(load_workbook(pipeline_result.path("competition_workbook"))["Judges"])
    count = len(pipeline_result.judging.judges_on("Saturday"))
    assert f"{count} people judging" in text
    below = [p for p in pipeline_result.judging.places if p.judge and p.levels_below]
    if below:
        assert any(t.startswith(f"{len(below)} place") and "below the level needed" in t for t in text)


def test_the_medals_sheet_gives_the_ceremony_time(pipeline_result):
    text = sheet_text(load_workbook(pipeline_result.path("competition_workbook"))["Medals"])
    assert "Saturday 16:15 - 16:45, straight after set-down" in text


def test_every_competitor_appears_in_the_a_to_z_list(pipeline_result):
    text = set(sheet_text(load_workbook(pipeline_result.path("competition_workbook"))["Competitors"]))
    for flight in pipeline_result.timetable.days[0].flights:
        for entry in flight.entries:
            for name in entry.names:
                assert name in text


def test_names_sort_without_their_accents():
    names = ["Ava Tapia", "Aäron Óscar", "Áine Byrne", "aaron Smith"]
    assert sorted(names, key=_sort_name) == ["Aäron Óscar", "aaron Smith", "Áine Byrne", "Ava Tapia"]


def test_the_committed_workbook_exists():
    assert (COMMITTED_OUTPUTS / OUTPUT_FILES["competition_workbook"]).exists()
