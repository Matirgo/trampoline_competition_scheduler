"""Write the competitor list to a formatted Excel workbook, one sheet per discipline."""

import logging

import pandas as pd

from .flights import split_with_settings

logger = logging.getLogger(__name__)

SHEET_TITLES = {
    "TRA Flights": "TRAMPOLINE INDIVIDUAL COMPETITORS",
    "DMT Flights": "DOUBLE-MINI TRAMPOLINE COMPETITORS",
    "TUM Flights": "TUMBLING COMPETITORS",
    "SYN Flights": "SYNCHRONISED TRAMPOLINE COMPETITORS",
}

# Sheet name, discipline, and whether to add " +" to each class heading.
SHEETS = [
    ("TRA Flights", "TRI", True),
    ("DMT Flights", "DMT", False),
    ("TUM Flights", "TUM", False),
    ("SYN Flights", "TRS", False),
]

BLUE = "#D9E1F2"


def _display_text(value):
    """Cell text for width calculations: blank for missing values."""
    return "" if pd.isna(value) else str(value)


def format_discipline_sheet(df_subset, add_plus=False, flight_settings=None):
    """
    Lay out one discipline as side-by-side blocks, one block per class.

    Each block has a heading row, "#/Name/Club" column headers, then each
    flight as a "Flight N" row followed by its competitors. Blocks are padded
    to the same height and separated by a blank column.

    Returns the laid-out data frame, the class headings, and the number of
    competitors in each class.
    """
    if df_subset.empty:
        return pd.DataFrame(), [], []

    group_blocks = []
    level_titles = []
    group_sizes = []

    for class_name in df_subset["ClassName"].drop_duplicates():
        class_display = class_name.replace("Women", "Ladies")
        if add_plus:
            class_display += " +"
        level_titles.append(class_display)

        group = df_subset[df_subset["ClassName"] == class_name].reset_index(drop=True)
        group.insert(0, "#", range(1, len(group) + 1))
        group = group[["#", "Name", "Club"]]

        flights = split_with_settings(group, flight_settings)
        group_sizes.append(sum(len(f) for f in flights))

        level_blank = pd.DataFrame([["", "", ""]], columns=group.columns)
        col_headers = pd.DataFrame([["#", "Name", "Club"]], columns=group.columns)
        spacer = pd.DataFrame([["", "", ""]], columns=group.columns)
        full_block = pd.concat([level_blank, col_headers, spacer], ignore_index=True)

        for i, flight_df in enumerate(flights, start=1):
            empty_row = pd.DataFrame([["", "", ""]], columns=group.columns)
            flight_header = pd.DataFrame([[f"Flight {i}", "", ""]], columns=group.columns)
            full_block = pd.concat([full_block, empty_row, flight_header, flight_df], ignore_index=True)

        group_blocks.append(full_block)

    max_height = max(len(g) for g in group_blocks)
    for i, block in enumerate(group_blocks):
        group_blocks[i] = block.reindex(range(max_height)).reset_index(drop=True)

    spaced_blocks = []
    for i, block in enumerate(group_blocks):
        spaced_blocks.append(block)
        if i < len(group_blocks) - 1:
            spaced_blocks.append(pd.DataFrame([""] * max_height, columns=[""]))

    final_df = pd.concat(spaced_blocks, axis=1)
    return final_df, level_titles, group_sizes


def write_formatted(sheet_name, df_subset, writer, add_plus=False, flight_settings=None):
    """Write one discipline's sheet: title, class headings, and a boxed area per flight."""
    workbook = writer.book

    formatted_df, levels, _group_sizes = format_discipline_sheet(df_subset, add_plus, flight_settings)
    if formatted_df.empty:
        return

    stripped_sheet_name = sheet_name.strip()
    apply_flight_formatting = stripped_sheet_name in SHEET_TITLES
    logger.debug("Sheet %r: apply_flight_formatting=%s", sheet_name, apply_flight_formatting)
    logger.debug("Preview of %s:\n%s", stripped_sheet_name, formatted_df.head(10).to_string())

    startrow = 3
    startcol = 1

    worksheet = workbook.add_worksheet(sheet_name)
    writer.sheets[sheet_name] = worksheet

    level_header_format = workbook.add_format({
        "bold": True, "align": "center", "valign": "vcenter", "bg_color": BLUE, "border": 2,
    })
    column_header_format = workbook.add_format({
        "bold": True, "align": "center", "valign": "vcenter", "border": 2,
    })
    flight_header_format = workbook.add_format({
        "bold": True, "align": "center", "valign": "vcenter", "bg_color": BLUE, "border": 2,
    })
    bright_blue = workbook.add_format({"bg_color": BLUE})
    title_format = workbook.add_format({
        "bold": True, "font_size": 16, "align": "center", "valign": "vcenter",
        "bg_color": BLUE, "border": 2,
    })

    # Write every row except flight headers, which are merged and formatted below.
    for r in range(formatted_df.shape[0]):
        first_cell = formatted_df.iat[r, 0]
        if isinstance(first_cell, str) and first_cell.strip().startswith("Flight"):
            continue
        for c in range(formatted_df.shape[1]):
            val = formatted_df.iat[r, c]
            worksheet.write(startrow + r, startcol + c, val if pd.notna(val) else "")

    # Title across the top two rows.
    sheet_title = SHEET_TITLES.get(stripped_sheet_name, "COMPETITORS")
    total_cols = startcol + formatted_df.shape[1]
    for row in range(2):
        for col in range(startcol, total_cols):
            worksheet.write(row, col, "", bright_blue)
    worksheet.merge_range(0, startcol, 1, total_cols - 1, sheet_title, title_format)

    # Format each class block: heading, column headers, and a box around each flight.
    col = 0
    level_index = 0
    while level_index < len(levels):
        if col + 2 >= formatted_df.shape[1]:
            break

        abs_col_start = startcol + col
        abs_col_end = abs_col_start + 2

        level_row = startrow
        worksheet.merge_range(level_row, abs_col_start, level_row, abs_col_end,
                              levels[level_index], level_header_format)

        col_header_row = level_row + 1
        for c in range(abs_col_start, abs_col_end + 1):
            val = formatted_df.iloc[1, col + (c - abs_col_start)]
            worksheet.write(col_header_row, c, val, column_header_format)

        # row_ptr and comp_row are sheet rows, which start `startrow` rows
        # below the table. Stopping at len(formatted_df) instead skipped the
        # last rows of the table, so the end of a flight, or all of a small
        # class, was left without a box.
        row_ptr = startrow + 3
        max_row = startrow + len(formatted_df)

        while row_ptr < max_row:
            flight_cell_text = None
            for offset in range(3):
                check_val = formatted_df.iat[row_ptr - startrow, col + offset]
                if isinstance(check_val, str) and check_val.strip().startswith("Flight"):
                    flight_cell_text = check_val.strip()
                    break

            if apply_flight_formatting and flight_cell_text:
                worksheet.merge_range(row_ptr, abs_col_start, row_ptr, abs_col_end,
                                      flight_cell_text, flight_header_format)

                comp_row = row_ptr + 1
                while (comp_row < max_row and
                       pd.notna(formatted_df.iat[comp_row - startrow, col]) and
                       not str(formatted_df.iat[comp_row - startrow, col]).strip().startswith("Flight")):

                    for c in range(abs_col_start, abs_col_end + 1):
                        val = formatted_df.iat[comp_row - startrow, c - startcol]

                        border_format = workbook.add_format()
                        if comp_row == row_ptr + 1:
                            border_format.set_top(2)

                        is_last_row_in_flight = False
                        if comp_row + 1 >= max_row:
                            is_last_row_in_flight = True
                        else:
                            next_row_vals = [
                                formatted_df.iat[comp_row + 1 - startrow, col + offset]
                                for offset in range(3)
                            ]
                            if all(pd.isna(v) or str(v).strip() == "" or str(v).strip().startswith("Flight")
                                   for v in next_row_vals):
                                is_last_row_in_flight = True

                        if is_last_row_in_flight:
                            border_format.set_bottom(2)
                        if c == abs_col_start:
                            border_format.set_left(2)
                        if c == abs_col_end:
                            border_format.set_right(2)

                        worksheet.write(comp_row, c, val if pd.notna(val) else "", border_format)

                    comp_row += 1

                if comp_row == row_ptr + 1:
                    comp_row += 1  # Skip an empty flight header.

                row_ptr = comp_row
            else:
                row_ptr += 1

        level_index += 1
        col += 4  # Next class block: 3 columns plus a spacer.

    # Column widths: narrow for blank and "#" columns, otherwise fit the text.
    for i in range(formatted_df.shape[1]):
        excel_col = startcol + i
        col_data = formatted_df.iloc[:, i].map(_display_text)

        if col_data.str.strip().eq("").all():
            worksheet.set_column(excel_col, excel_col, 1)
        elif formatted_df.columns[i] == "#":
            worksheet.set_column(excel_col, excel_col, 3.5)
        else:
            max_len = col_data.map(len).max()
            worksheet.set_column(excel_col, excel_col, min(max(5, max_len + 1), 30))

    worksheet.set_column(0, 0, 1)  # Padding on the far left.


def write_competitor_workbook(path, by_discipline, flight_settings=None):
    """Write the TRA, DMT, TUM and SYN sheets. Disciplines with no competitors are skipped."""
    with pd.ExcelWriter(path, engine="xlsxwriter") as writer:
        for sheet_name, discipline, add_plus in SHEETS:
            write_formatted(sheet_name, by_discipline[discipline], writer, add_plus=add_plus,
                            flight_settings=flight_settings)
