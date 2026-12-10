"""
The pipeline must keep producing the committed sample outputs.

If a change is meant to alter an output, regenerate it with
`python -m trampoline_scheduler` and commit the new file with the change.
"""

import pandas as pd
import pytest
from openpyxl import load_workbook

from conftest import COMMITTED_OUTPUTS
from trampoline_scheduler.pipeline import OUTPUT_FILES

CSV_OUTPUTS = ["competitors", "judges", "typed", "organised", "flights", "people", "match_report",
               "flight_groups", "timetable", "judging_panels", "judge_days", "medals"]


@pytest.mark.parametrize("name", CSV_OUTPUTS)
def test_csv_outputs_match_the_committed_files(pipeline_result, name):
    produced = pipeline_result.path(name).read_bytes()
    committed = (COMMITTED_OUTPUTS / OUTPUT_FILES[name]).read_bytes()
    assert produced == committed, f"{OUTPUT_FILES[name]} changed"


def workbook_values(path):
    workbook = load_workbook(path)
    return {
        sheet.title: (
            [[cell.value for cell in row] for row in sheet.iter_rows()],
            sorted(str(r) for r in sheet.merged_cells.ranges),
        )
        for sheet in workbook
    }


@pytest.mark.parametrize("name", ["workbook", "judging_report", "competition_workbook"])
def test_workbooks_match_the_committed_files(pipeline_result, name):
    produced = workbook_values(pipeline_result.path(name))
    committed = workbook_values(COMMITTED_OUTPUTS / OUTPUT_FILES[name])
    assert produced == committed, f"{OUTPUT_FILES[name]} changed"


def test_every_competitor_is_in_a_flight(pipeline_result):
    with_flights = pd.read_csv(pipeline_result.path("flights"), encoding="utf-8-sig")
    assert with_flights["flight"].notna().all()


def test_every_person_in_the_people_file_is_unique(pipeline_result):
    people = pd.read_csv(pipeline_result.path("people"), encoding="utf-8-sig")
    assert not people.duplicated(subset=["Name", "Club"]).any()
