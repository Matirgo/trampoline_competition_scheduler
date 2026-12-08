"""The boxes drawn around each flight in the competitor workbook."""

import pandas as pd
import pytest
from openpyxl import load_workbook

from trampoline_scheduler.export import write_competitor_workbook


def flight_boxes(sheet):
    """
    For every "Flight N" heading, the cells of the competitors listed under it:
    a list of (heading, [(row, first_col, last_col), ...]).
    """
    boxes = []
    for merged in sheet.merged_cells.ranges:
        heading = sheet.cell(merged.min_row, merged.min_col).value
        if not (isinstance(heading, str) and heading.startswith("Flight")):
            continue
        rows = []
        row = merged.min_row + 1
        while sheet.cell(row, merged.min_col).value not in (None, ""):
            rows.append((row, merged.min_col, merged.max_col))
            row += 1
        boxes.append((heading, rows))
    return boxes


def assert_boxes_are_closed(sheet):
    boxes = flight_boxes(sheet)
    assert boxes, f"{sheet.title} has no flights"
    for heading, rows in boxes:
        assert rows, f"{sheet.title} {heading} has no competitors"
        for i, (row, first_col, last_col) in enumerate(rows):
            where = f"{sheet.title} {heading}, row {row}"
            assert sheet.cell(row, first_col).border.left.style, f"{where}: no left border"
            assert sheet.cell(row, last_col).border.right.style, f"{where}: no right border"
            for col in range(first_col, last_col + 1):
                border = sheet.cell(row, col).border
                if i == 0:
                    assert border.top.style, f"{where}: no top border"
                if i == len(rows) - 1:
                    assert border.bottom.style, f"{where}: no bottom border"


def test_every_flight_in_the_sample_workbook_is_fully_boxed(pipeline_result):
    for sheet in load_workbook(pipeline_result.path("workbook")):
        assert_boxes_are_closed(sheet)


def entries(class_sizes, discipline="DMT"):
    rows = [
        {"Name": f"{class_name} competitor {i}", "Club": "DCU", "ClassName": class_name}
        for class_name, size in class_sizes.items()
        for i in range(size)
    ]
    return pd.DataFrame(rows)


@pytest.mark.parametrize("class_sizes", [
    {"DMT Level 1": 1},
    {"DMT Level 1": 2},
    {"DMT Level 1": 2, "DMT Level 2": 1},
    {"DMT Level 1": 30, "DMT Level 2": 2},
])
def test_small_classes_are_boxed_too(tmp_path, class_sizes):
    empty = pd.DataFrame(columns=["Name", "Club", "ClassName"])
    path = tmp_path / "workbook.xlsx"
    write_competitor_workbook(path, {"TRI": empty, "DMT": entries(class_sizes), "TUM": empty, "TRS": empty})
    assert_boxes_are_closed(load_workbook(path)["DMT Flights"])
