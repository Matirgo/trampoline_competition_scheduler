"""
The competition workbook: the timetable, the judging panels and the
competitors, each on its own sheet of one Excel file, in that order.

- Timetable: each day as a grid, with panels across and times down in
  5-minute rows. Each flight's warm-up and competing time is a coloured block
  on its panel. Set-up, warm-ups, the break and set-down run across every panel.
- Judges: the number of people judging each day (the paid lunches), anything
  to check, every panel with its judges, and every judge's day.
- Competitors: every flight in running order, then every competitor A to Z
  with when and where they compete.
"""

import unicodedata

import pandas as pd

from .judging import judge_rows
from .levels import LEVEL_NAMES
from .settings import PANEL_ROLES, minutes_of
from .timetable import TRAMPOLINE, clock, competing_window, venue_panels

BLUE = "#D9E1F2"
GREY = "#E7E6E6"
DARK = "#1F3864"

# Competing and warm-up colours for each discipline.
DISCIPLINE_COLOURS = {
    "TRI": ("#9DC3E6", "#DEEBF7"),
    "TRS": ("#C9B3E6", "#EDE4F7"),
    "DMT": ("#A9D18E", "#E2F0D9"),
    "TUM": ("#F4B183", "#FBE5D6"),
}
DAY_WIDE_COLOURS = {
    "Set-up": GREY, "General warm-up": "#FFF2CC", "Break": "#FFE699",
    "Warm-up after break": "#FFF2CC", "Set-down": GREY,
}
FLAG = "#FFEB9C"
EMPTY = "#FFC7CE"


class _Formats:
    def __init__(self, book):
        self.book = book
        self._cache = {}

    def get(self, **props):
        key = tuple(sorted(props.items()))
        if key not in self._cache:
            self._cache[key] = self.book.add_format(props)
        return self._cache[key]

    @property
    def title(self):
        return self.get(bold=True, font_size=16, font_color="white", bg_color=DARK, valign="vcenter")

    @property
    def heading(self):
        return self.get(bold=True, font_size=12, font_color=DARK, bottom=2, bottom_color=DARK)

    @property
    def header(self):
        return self.get(bold=True, bg_color=BLUE, border=1, align="center", valign="vcenter", text_wrap=True)

    @property
    def cell(self):
        return self.get(border=1, valign="top")

    @property
    def wrap(self):
        return self.get(border=1, valign="top", text_wrap=True)

    @property
    def note(self):
        return self.get(italic=True, font_color="#595959", text_wrap=True, valign="top")


def _merge(sheet, first_row, first_col, last_row, last_col, value, fmt):
    if first_row == last_row and first_col == last_col:
        sheet.write(first_row, first_col, value, fmt)
    else:
        sheet.merge_range(first_row, first_col, last_row, last_col, value, fmt)


def write_competition_workbook(path, timetable, judging):
    """Write the Timetable, Judges and Competitors sheets."""
    with pd.ExcelWriter(path, engine="xlsxwriter") as writer:
        formats = _Formats(writer.book)
        _timetable_sheet(writer.book, timetable, formats)
        _judges_sheet(writer.book, timetable, judging, formats)
        _competitors_sheet(writer.book, timetable, formats)


# ---------------------------------------------------------------------------
# Timetable
# ---------------------------------------------------------------------------

def _day_events(plan, settings):
    """(start, end, activity) for the day-wide activities."""
    t = settings.timings
    day_start = minutes_of(plan.day.start)
    first, _ = competing_window(plan.day, settings)
    events = [(day_start, day_start + t.setup_minutes, "Set-up"),
              (day_start + t.setup_minutes, first, "General warm-up")]
    if plan.break_start is not None:
        after = plan.break_start + t.break_minutes
        events.append((plan.break_start, after, "Break"))
        if t.after_break_warmup_minutes:
            events.append((after, after + t.after_break_warmup_minutes, "Warm-up after break"))
    end = plan.last_end or first
    events.append((end, end + t.setdown_minutes, "Set-down"))
    return [(s, e, a) for s, e, a in events if e > s]


def _timetable_sheet(book, timetable, formats):
    sheet = book.add_worksheet("Timetable")
    settings = timetable.settings
    panels = venue_panels(settings)
    columns = len(panels)
    sheet.set_column(0, 0, 8)
    sheet.set_column(1, columns, 30)
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)
    sheet.hide_gridlines(2)

    _merge(sheet, 0, 0, 1, columns, "COMPETITION TIMETABLE", formats.title)
    row = 2
    if timetable.notes:
        for issue, detail in timetable.notes:
            _merge(sheet, row, 0, row, columns, f"{issue}: {detail}", formats.get(bg_color=FLAG, text_wrap=True))
            row += 1
    row += 1

    time_format = formats.get(font_size=9, align="right", valign="top", font_color="#595959", top=1,
                              top_color="#D9D9D9")
    hour_format = formats.get(font_size=9, bold=True, align="right", valign="top", top=1)
    for plan in timetable.days:
        if not plan.flights and not plan.unplaced:
            continue
        day_start = minutes_of(plan.day.start)
        events = _day_events(plan, settings)
        day_end = max(e for _, e, _ in events)
        _merge(sheet, row, 0, row, columns, plan.day.name.upper(), formats.get(
            bold=True, font_size=13, font_color="white", bg_color="#2F5597", align="center"))
        row += 1
        sheet.write(row, 0, "Time", formats.header)
        for col, panel in enumerate(panels, start=1):
            sheet.write(row, col, panel.name, formats.header)
        sheet.set_row(row, 30)
        top = row + 1

        def row_of(minutes):
            return top + (minutes - day_start) // 5

        for minutes in range(day_start, day_end, 5):
            sheet.write(row_of(minutes), 0, clock(minutes), hour_format if minutes % 60 == 0 else time_format)

        for start, end, activity in events:
            _merge(sheet, row_of(start), 1, row_of(end) - 1, columns,
                   f"{activity}  {clock(start)}-{clock(end)}",
                   formats.get(bg_color=DAY_WIDE_COLOURS[activity], align="center", valign="vcenter",
                               border=1, italic=True))

        if plan.flights:
            first, last = min(f.warmup_start for f in plan.flights), plan.last_end
            for panel in plan.unused_trampolines:
                col = panels.index(panel) + 1
                _merge(sheet, row_of(first), col, row_of(last) - 1, col, "Free bouncing",
                       formats.get(pattern=8, bg_color="#F2F2F2", fg_color="#F2F2F2", align="center",
                                   valign="vcenter", font_color="#7F7F7F", border=1))

        for flight in plan.flights:
            col = panels.index(flight.panel) + 1
            competing, warming = DISCIPLINE_COLOURS.get(flight.group.discipline, (BLUE, BLUE))
            flight_label = (f"Flight {flight.number} of {len(flight.group.flights)}"
                            if len(flight.group.flights) > 1 else "")
            _merge(sheet, row_of(flight.warmup_start), col, row_of(flight.start) - 1, col,
                   f"Warm-up: {flight.group.name} {flight_label}".strip(),
                   formats.get(bg_color=warming, font_size=9, align="center", valign="vcenter",
                               text_wrap=True, border=1, italic=True))
            per = f"{flight.minutes_per_competitor:.1f}".rstrip("0").rstrip(".")
            short = (flight.end - flight.start) // 5 <= 2  # Two rows or fewer: one small line.
            if short:
                text = " ".join(part for part in (flight.group.name, flight_label,
                                                   f"{clock(flight.start)}-{clock(flight.end)}") if part)
            else:
                text = "\n".join(part for part in (
                    flight.group.name, flight_label,
                    f"{clock(flight.start)}-{clock(flight.end)} · {len(flight.entries)} competitors · {per} min each",
                ) if part)
            _merge(sheet, row_of(flight.start), col, row_of(flight.end) - 1, col, text,
                   formats.get(bg_color=competing, bold=True, align="center", valign="vcenter",
                               text_wrap=True, border=2, **({"font_size": 8} if short else {})))
        row = row_of(day_end) + 1

        for group in plan.unplaced:
            _merge(sheet, row, 0, row, columns, f"Not placed: {group.name} ({group.entry_count} competitors)",
                   formats.get(bg_color=EMPTY, bold=True))
            row += 1
        row += 2

    sheet.freeze_panes(4, 1)


# ---------------------------------------------------------------------------
# Judges
# ---------------------------------------------------------------------------

def _judges_sheet(book, timetable, judging, formats):
    sheet = book.add_worksheet("Judges")
    widths = [12, 24, 36, 13, 20, 24, 18, 36]
    for col, width in enumerate(widths):
        sheet.set_column(col, col, width)
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)
    last_col = len(widths) - 1
    _merge(sheet, 0, 0, 1, last_col, "JUDGING PANELS", formats.title)

    row = 3
    sheet.write(row, 0, "Paid lunches", formats.heading)
    row += 1
    for plan in timetable.days:
        if plan.flights:
            count = len(judging.judges_on(plan.day.name))
            sheet.write(row, 0, plan.day.name, formats.get(bold=True))
            sheet.write(row, 1, f"{count} people judging")
            row += 1

    row += 1
    sheet.write(row, 0, "Things to check", formats.heading)
    row += 1
    below = [p for p in judging.places if p.judge is not None and p.levels_below]
    checks = []
    if below:
        checks.append(
            f"{len(below)} place{'s' if len(below) != 1 else ''} use{'s' if len(below) == 1 else ''} a judge "
            "below the level needed, highlighted below. Panels are kept as qualified as possible before "
            "keeping the number of judges down, so using fewer judges would have meant more of these.")
    if judging.unfilled:
        checks.append(f"{len(judging.unfilled)} place{'s' if len(judging.unfilled) != 1 else ''} could not be "
                      "filled, shown in red below.")
    other = [p for p in judging.flagged if not p.levels_below]
    if other:
        checks.append(f"{len(other)} other place{'s are' if len(other) != 1 else ' is'} flagged in the Note column.")
    if not checks:
        checks.append("Nothing to check: every place has a qualified judge.")
    for text in checks:
        _merge(sheet, row, 0, row, last_col, text, formats.get(text_wrap=True, valign="top"))
        sheet.set_row(row, 30)
        row += 1

    row += 1
    sheet.write(row, 0, "Panels", formats.heading)
    row += 1
    headers = ["Day", "Panel", "Flight group", "Judges' time", "Role", "Judge", "Club", "Note"]
    for col, header in enumerate(headers):
        sheet.write(row, col, header, formats.header)
    header_row = row
    row += 1

    by_group = {}
    for place in judging.places:
        by_group.setdefault((place.day, id(place.group)), []).append(place)
    for places in by_group.values():
        first = places[0]
        group_format = formats.get(border=1, valign="vcenter", text_wrap=True, bold=True)
        end_row = row + len(places) - 1
        level = LEVEL_NAMES[first.group.judge_level]
        _merge(sheet, row, 0, end_row, 0, first.day, group_format)
        _merge(sheet, row, 1, end_row, 1, first.panel.name, group_format)
        _merge(sheet, row, 2, end_row, 2, f"{first.group.name}\nJudges at {level} level", group_format)
        _merge(sheet, row, 3, end_row, 3, f"{clock(first.start)}-{clock(first.end)}", group_format)
        for place in places:
            colour = EMPTY if place.judge is None else FLAG if place.note else None
            fmt = formats.get(border=1, valign="top", **({"bg_color": colour} if colour else {}))
            wrap = formats.get(border=1, valign="top", text_wrap=True, **({"bg_color": colour} if colour else {}))
            sheet.write(row, 4, PANEL_ROLES[place.role], fmt)
            sheet.write(row, 5, place.judge.name if place.judge else "", fmt)
            sheet.write(row, 6, place.judge.club if place.judge else "", fmt)
            sheet.write(row, 7, place.note, wrap)
            row += 1
        # A thick line between panels.
        for col in range(len(headers)):
            sheet.write_blank(row, col, None, formats.get(top=2))
        row += 1
    sheet.freeze_panes(header_row + 1, 0)

    row += 1
    sheet.write(row, 0, "Every judge's day", formats.heading)
    row += 1
    headers = ["Day", "Name", "Panels", "Minutes", "Has a break", "Club", "Competes in", "Judging"]
    for col, header in enumerate(headers):
        sheet.write(row, col, header, formats.header)
    row += 1
    for judge in judge_rows(judging, timetable):
        values = [judge["Day"], judge["Name"], judge["Panels"], judge["Minutes Judging"], judge["Has a Break"],
                  judge["Club"], judge["Competes"] or "", judge["Roles"].replace("; ", "\n")]
        no_break = judge["Has a Break"] != "Yes"
        for col, value in enumerate(values):
            props = {"border": 1, "valign": "top", "text_wrap": col == 7}
            if no_break and col == 4:
                props["bg_color"] = FLAG
            sheet.write(row, col, value, formats.get(**props))
        row += 1


# ---------------------------------------------------------------------------
# Competitors
# ---------------------------------------------------------------------------

def _sort_name(name):
    """A name for sorting A to Z, with accents ignored: "Aäron" sorts as "Aaron"."""
    text = unicodedata.normalize("NFKD", name)
    return "".join(c for c in text if not unicodedata.combining(c)).casefold()


def _competitors_sheet(book, timetable, formats):
    sheet = book.add_worksheet("Competitors")
    widths = [12, 16, 24, 36, 12, 5, 40, 20, 44]
    for col, width in enumerate(widths):
        sheet.set_column(col, col, width)
    sheet.fit_to_pages(1, 0)
    last_col = len(widths) - 1
    _merge(sheet, 0, 0, 1, last_col, "COMPETITORS", formats.title)

    row = 3
    sheet.write(row, 0, "Running order", formats.heading)
    _merge(sheet, row + 1, 0, row + 1, last_col,
           "Each flight in time order, with its competitors in the order they compete. Everyone competes twice "
           "in their flight.", formats.note)
    row += 2
    headers = ["Day", "Time", "Panel", "Flight group", "Flight", "#", "Name", "Club", "Class"]
    for col, header in enumerate(headers):
        sheet.write(row, col, header, formats.header)
    header_row = row
    row += 1

    everyone = []
    for plan in timetable.days:
        for flight in sorted(plan.flights, key=lambda f: (f.warmup_start, f.panel.kind != TRAMPOLINE,
                                                          f.panel.number)):
            entries = flight.entries
            end_row = row + len(entries) - 1
            colour, _ = DISCIPLINE_COLOURS.get(flight.group.discipline, (BLUE, BLUE))
            group_format = formats.get(border=1, valign="vcenter", text_wrap=True, bold=True, bg_color=colour)
            _merge(sheet, row, 0, end_row, 0, plan.day.name, group_format)
            _merge(sheet, row, 1, end_row, 1, f"Warm-up {clock(flight.warmup_start)}\n"
                                              f"Competing {clock(flight.start)}-{clock(flight.end)}", group_format)
            _merge(sheet, row, 2, end_row, 2, flight.panel.name, group_format)
            _merge(sheet, row, 3, end_row, 3, flight.group.name, group_format)
            _merge(sheet, row, 4, end_row, 4, f"{flight.number} of {len(flight.group.flights)}", group_format)
            for order, entry in enumerate(entries, start=1):
                sheet.write(row, 5, order, formats.get(border=1, align="center"))
                sheet.write(row, 6, entry.name, formats.wrap)
                sheet.write(row, 7, entry.club, formats.cell)
                sheet.write(row, 8, entry.class_name, formats.cell)
                for name in entry.names:
                    everyone.append((name, entry, plan, flight, order))
                row += 1
            for col in range(len(headers)):
                sheet.write_blank(row, col, None, formats.get(top=2))
            row += 1
    sheet.freeze_panes(header_row + 1, 0)

    row += 1
    sheet.write(row, 0, "Competitors A to Z", formats.heading)
    row += 1
    headers = ["Day", "Warm-up", "Competing", "Name", "Club", "#", "Class", "Panel", "Flight group"]
    for col, header in enumerate(headers):
        sheet.write(row, col, header, formats.header)
    row += 1
    for name, entry, plan, flight, order in sorted(everyone, key=lambda e: (_sort_name(e[0]), e[1].club,
                                                                             e[2].day.name, e[3].start)):
        values = [plan.day.name, clock(flight.warmup_start), f"{clock(flight.start)}-{clock(flight.end)}", name,
                  entry.club, order, entry.class_name, flight.panel.name,
                  f"{flight.group.name}, flight {flight.number} of {len(flight.group.flights)}"]
        for col, value in enumerate(values):
            sheet.write(row, col, value, formats.get(border=1, align="center") if col == 5 else formats.cell)
        row += 1
