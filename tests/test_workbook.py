"""The competition workbook."""

from openpyxl import load_workbook

from conftest import COMMITTED_OUTPUTS
from trampoline_scheduler.pipeline import OUTPUT_FILES
from trampoline_scheduler.workbook import _sort_name


def sheet_text(sheet):
    return [str(cell.value) for row in sheet.iter_rows() for cell in row if cell.value is not None]


def test_the_sheets_are_in_the_order_organisers_use_them(pipeline_result):
    workbook = load_workbook(pipeline_result.path("competition_workbook"))
    assert workbook.sheetnames == ["Timetable", "Judges", "Judges' Days", "Running Order", "Classes",
                                   "Competitors A to Z", "Medals"]


def test_the_timetable_shows_every_flight_and_the_day_wide_activities(pipeline_result):
    text = " ".join(sheet_text(load_workbook(pipeline_result.path("competition_workbook"))["Timetable"]))
    for flight in pipeline_result.timetable.days[0].flights:
        assert flight.group.name in text
    for activity in ("Set-Up", "General Warm-Up", "Lunch Break", "ELITE WALKOUT", "Warm-Up After Lunch",
                     "Set-Down", "MEDAL CEREMONY"):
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
    assert "Saturday 16:30 - 17:00, straight after set-down" in text


def test_every_competitor_appears_in_the_a_to_z_list(pipeline_result):
    text = set(sheet_text(load_workbook(pipeline_result.path("competition_workbook"))["Competitors A to Z"]))
    for flight in pipeline_result.timetable.days[0].flights:
        for entry in flight.entries:
            for name in entry.names:
                assert name in text


def test_names_sort_without_their_accents():
    names = ["Ava Tapia", "Aäron Óscar", "Áine Byrne", "aaron Smith"]
    assert sorted(names, key=_sort_name) == ["Aäron Óscar", "aaron Smith", "Áine Byrne", "Ava Tapia"]


def test_the_committed_workbook_exists():
    assert (COMMITTED_OUTPUTS / OUTPUT_FILES["competition_workbook"]).exists()


def test_every_judge_s_day_is_its_own_sheet(pipeline_result):
    sheet = load_workbook(pipeline_result.path("competition_workbook"))["Judges' Days"]
    assert [c.value for c in sheet[3]][:6] == ["Day", "Name", "Club", "Panels", "Minutes", "Has a Break"]
    assert sheet.max_row - 3 == sum(len(pipeline_result.judging.judges_on(d.day.name))
                                    for d in pipeline_result.timetable.days if d.flights)
    assert "Every judge's day" not in sheet_text(load_workbook(pipeline_result.path("competition_workbook"))["Judges"])


def test_the_running_order_has_a_column_for_each_panel_in_the_order_its_flights_run(pipeline_result):
    workbook = load_workbook(pipeline_result.path("competition_workbook"))
    sheet = workbook["Running Order"]
    plan = pipeline_result.timetable.days[0]
    for flight_panel in {f.panel for f in plan.flights}:
        # The panel's heading, then its flight groups down the same column, in running order.
        heading = next(c for row in sheet.iter_rows() for c in row if c.value == flight_panel.name.upper())
        column = [sheet.cell(r, heading.column).value for r in range(heading.row + 1, sheet.max_row + 1)]
        groups = list(dict.fromkeys(f.group.name for f in sorted(plan.flights, key=lambda f: f.warmup_start)
                                    if f.panel == flight_panel))
        assert [v for v in column if v in groups] == groups


def test_the_classes_sheet_lists_every_class_lowest_level_first(pipeline_result):
    text = sheet_text(load_workbook(pipeline_result.path("competition_workbook"))["Classes"])
    tri = [t for t in text if t.endswith((" Men", " Women")) and not t.startswith("Synchro")]
    levels = ["Novice", "Intermediate", "Intervanced", "Advanced", "Elite", "Elite-Pro"]
    order = [levels.index(t.rsplit(" ", 1)[0]) for t in tri if t.rsplit(" ", 1)[0] in levels]
    assert order == sorted(order) and order
