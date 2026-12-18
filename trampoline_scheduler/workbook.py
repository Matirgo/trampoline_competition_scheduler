"""
The competition workbook: the timetable, the judging panels, the
competitors and the medals, each on its own sheet of one Excel file, in that
order.

The look follows the timetables organisers already use: every panel has its
own colour, used for its column on the timetable, its judging panels and its
flights. Competing is the darker shade and warm-up the lighter one.

- Timetable: each day as a grid, with panels across and times down in
  5-minute rows. Each flight's warm-up and competing time is a block on its
  panel. Set-up, warm-ups, the break, the Elite Walkout, set-down and the
  medal ceremony run across every panel.
- Judges: the number of people judging each day (the paid lunches), anything
  to check, every panel with its judges' roles across, and every judge's day.
- Competitors: a card for every flight group, with its flights and their
  competitors in competing order, then every competitor A to Z.
- Medals: how many gold, silver and bronze medals to order, for each day and
  for each class.
"""

import unicodedata

import pandas as pd

from .judging import judge_rows
from .levels import LEVEL_NAMES
from .medals import MEDALS, medal_totals
from .settings import day_title, minutes_of, off_timetable_jobs, previous_day
from .timetable import (
    DMT, TRAMPOLINE, TUMBLING, clock, day_wide_events, free_bouncing, venue_panels,
)

FONT = "Arial"

# (light, dark) for each trampoline in number order, then DMT and tumbling.
# The light shade is for headers and warm-ups, the dark for competing.
TRAMPOLINE_COLOURS = [
    ("#F4CCCC", "#EA9999"),  # Pink
    ("#C9DAF8", "#A4C2F4"),  # Blue
    ("#D9EAD3", "#B6D7A8"),  # Green
    ("#FFF2CC", "#FFE599"),  # Yellow
    ("#FCE5CD", "#F9CB9C"),  # Orange
]
KIND_COLOURS = {DMT: ("#EAD1DC", "#D5A6BD"), TUMBLING: ("#D9D2E9", "#B4A7D6")}

GREY = "#EFEFEF"
PEACH = "#FCE5CD"
DAY_COLOURS = ["#D9D2E9", "#C9DAF8", "#FCE5CD"]
DAY_WIDE = {
    "Set-up": ("Set-Up", GREY),
    "General warm-up": ("General Warm-Up", GREY),
    "Break": ("Lunch Break", PEACH),
    "Elite Walkout": ("ELITE WALKOUT", "#B6D7A8"),
    "Warm-up after break": ("Warm-Up After Lunch", GREY),
    "Free bouncing": ("Free Bouncing", "#D9EAD3"),
    "Set-down": ("Set-Down", "#EAD1DC"),
    "Medal ceremony": ("MEDAL CEREMONY", "#FFE599"),
    "Display set-up": ("Display Set-Up", GREY),
    "Display warm-up": ("Display Warm-Up", "#D9EAD3"),
    "Display": ("DISPLAY", "#B4A7D6"),
    "Display set-down": ("Display Set-Down", GREY),
}
TITLE = "#EA9999"
SECTIONS = {"TRI": ("TRAMPOLINE", "#CFE2F3"), "TRS": ("SYNCHRO", "#D0E0E3"),
            "DMT": ("DMT", "#EAD1DC"), "TUM": ("TUMBLING", "#D9D2E9")}
FLAG = "#FFEB9C"
EMPTY = "#FFC7CE"
MEDAL_COLOURS = {"Gold": "#FFE599", "Silver": "#D9D9D9", "Bronze": "#F9CB9C", "Total": GREY}

# Roles left to right on a judging panel.
ROLE_COLUMNS = ("cjp", "execution", "dd", "hd", "desync", "time_of_flight",
                "digital_scorekeeper", "manual_scorekeeper", "marshal")
ROLE_SHORT = {"cjp": "CJP", "execution": "Ex", "dd": "DD", "hd": "HD", "desync": "Desync",
              "time_of_flight": "ToF", "digital_scorekeeper": "Digital Scorekeeper",
              "manual_scorekeeper": "Manual Scorekeeper", "marshal": "Marshal"}


def panel_colours(panel):
    """(light, dark) for a panel."""
    if panel.kind == TRAMPOLINE:
        return TRAMPOLINE_COLOURS[(panel.number - 1) % len(TRAMPOLINE_COLOURS)]
    return KIND_COLOURS[panel.kind]


class _Formats:
    def __init__(self, book):
        self.book = book
        self._cache = {}

    def get(self, **props):
        props = {"font_name": FONT, **props}
        key = tuple(sorted(props.items()))
        if key not in self._cache:
            self._cache[key] = self.book.add_format(props)
        return self._cache[key]

    def bar(self, colour, size=16, **props):
        """A coloured bar across the sheet, like the sheet and section titles."""
        return self.get(**{"bold": True, "font_size": size, "bg_color": colour, "align": "center",
                           "valign": "vcenter", "border": 1, **props})

    @property
    def heading(self):
        return self.get(bold=True, font_size=13, bottom=2)

    @property
    def header(self):
        return self.get(bold=True, border=1, align="center", valign="vcenter", text_wrap=True, bg_color=GREY)

    @property
    def cell(self):
        return self.get(border=1, valign="top")

    @property
    def note(self):
        return self.get(italic=True, font_color="#595959", text_wrap=True, valign="top")


def _merge(sheet, first_row, first_col, last_row, last_col, value, fmt):
    if first_row == last_row and first_col == last_col:
        sheet.write(first_row, first_col, value, fmt)
    else:
        sheet.merge_range(first_row, first_col, last_row, last_col, value, fmt)


def _things_to_check(sheet, row, last_col, notes, formats):
    """Write (issue, detail) notes as yellow bars. Returns the next row."""
    for issue, detail in notes:
        _merge(sheet, row, 0, row, last_col, f"{issue}: {detail}",
               formats.get(bg_color=FLAG, text_wrap=True, valign="vcenter", border=1))
        sheet.set_row(row, 30)
        row += 1
    return row


def write_competition_workbook(path, timetable, judging, medals=None, display=None):
    """
    Write the Timetable, Judges and Competitors sheets, then Medals if
    `medals` (ClassMedals) is given. `display` (display.DisplayPanel) adds the
    display's judges to the Judges sheet.
    """
    with pd.ExcelWriter(path, engine="xlsxwriter") as writer:
        formats = _Formats(writer.book)
        _timetable_sheet(writer.book, timetable, formats)
        # With two or more days, each day also gets its own sheet, with its
        # panel headings pinned (agreed 18 December 2026).
        shown = [plan for plan in timetable.days if plan.flights or plan.unplaced]
        if len(shown) > 1:
            for plan in shown:
                _timetable_sheet(writer.book, timetable, formats, only=plan)
        _judges_sheet(writer.book, timetable, judging, formats, display)
        _judges_days_sheet(writer.book, timetable, judging, formats)
        _running_order_sheet(writer.book, timetable, formats)
        _classes_sheet(writer.book, timetable, formats)
        _a_to_z_sheet(writer.book, timetable, formats)
        if medals is not None:
            _medals_sheet(writer.book, medals, formats, _ceremony(timetable))


# ---------------------------------------------------------------------------
# Timetable
# ---------------------------------------------------------------------------

def _column_runs(columns, taken):
    """Runs of neighbouring columns from 1 to `columns` that aren't `taken`, as (first, last)."""
    runs = []
    for col in range(1, columns + 1):
        if col in taken:
            continue
        if runs and runs[-1][1] == col - 1:
            runs[-1] = (runs[-1][0], col)
        else:
            runs.append((col, col))
    return runs


def _gaps(start, end, busy):
    """The parts of start to end that none of the `busy` (start, end) stretches cover."""
    gaps, cursor = [], start
    for s, e in sorted(busy):
        if e <= cursor or s >= end:
            continue
        if s > cursor:
            gaps.append((cursor, s))
        cursor = max(cursor, e)
    if cursor < end:
        gaps.append((cursor, end))
    return gaps


ROW_POINTS = 16  # The height of a 5-minute row.


def _block_size(text, rows, width, large, small=8):
    """
    The largest font size, up to `large`, at which bold `text` fits a block
    `rows` 5-minute rows tall and `width` characters wide.
    """
    for size in range(large, small, -1):
        per_line = max(1, int(width * 0.85 * 11 / size))
        lines = sum(max(1, -(-len(line) // per_line)) for line in text.split("\n"))
        if lines * size * 1.3 <= rows * ROW_POINTS - 2:
            return size
    return small


def day_sheet_name(day):
    """A day's own timetable sheet: "Timetable - Saturday", kept within Excel's 31 characters."""
    return f"Timetable - {day.name}"[:31]


def _day_notes(notes, plan, timetable):
    """The notes about `plan`'s day, and those about no day in particular."""
    names = [d.name for d in timetable.settings.days]
    return [(issue, detail) for issue, detail in notes
            if plan.day.name in detail or not any(name in detail for name in names)]


def _timetable_sheet(book, timetable, formats, only=None):
    """
    The timetable: every day, or with `only` (a DayPlan) just that day, on
    its own sheet. The panel headings are pinned when the sheet has one day,
    as Excel can only pin one set of rows per sheet.
    """
    sheet = book.add_worksheet(day_sheet_name(only.day) if only else "Timetable")
    settings = timetable.settings
    panels = venue_panels(settings)
    columns = len(panels)
    sheet.set_column(0, 0, 8)
    sheet.set_column(1, columns, 32)
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)
    sheet.set_default_row(ROW_POINTS)

    title = f"{day_title(only.day).upper()} TIMETABLE" if only else "COMPETITION TIMETABLE"
    _merge(sheet, 0, 0, 0, columns, title, formats.bar(TITLE, 25))
    sheet.set_row(0, 40)
    notes = _day_notes(timetable.notes, only, timetable) if only else timetable.notes
    row = _things_to_check(sheet, 1, columns, notes, formats) + 1
    drawn = [only] if only else [p for p in timetable.days if p.flights or p.unplaced]

    time_format = formats.get(bold=True, font_size=10, align="center", valign="top", font_color="#595959")
    hour_format = formats.get(bold=True, font_size=10, align="center", valign="top", top=1)
    for index, plan in enumerate(timetable.days):
        if not any(plan is d for d in drawn):
            continue
        day_start = minutes_of(plan.day.start)
        events = day_wide_events(plan, settings)
        # The day ends with its last flight or day-wide block, whichever is
        # later. A day with no set-down ends with its last flight.
        day_end = max([e for _, e, _ in events] + [f.end for f in plan.flights])
        _merge(sheet, row, 1, row, columns, f"{day_title(plan.day)} ({clock(day_start)} - {clock(day_end)})",
               formats.bar(DAY_COLOURS[index % len(DAY_COLOURS)], 24, border=2))
        sheet.set_row(row, 36)
        row += 1
        # Jobs that take no competition time, such as set-up the evening before, as notes.
        before, after = off_timetable_jobs(plan.day, previous_day(plan.day, settings.days))
        if before:
            row = _job_note(sheet, row, columns, before, formats)
        for col, panel in enumerate(panels, start=1):
            light, _ = panel_colours(panel)
            sheet.write(row, col, panel.name, formats.bar(light, 14, border=2))
        sheet.set_row(row, 24)
        # Excel pins one set of rows per sheet, so with two or more days the
        # first day's panel headings would stay pinned over the second. Only
        # a sheet with one day pins them (agreed 18 December 2026).
        if len(drawn) == 1:
            sheet.freeze_panes(row + 1, 1)
        top = row + 1

        def row_of(minutes):
            return top + (minutes - day_start) // 5

        for minutes in range(day_start, day_end, 5):
            sheet.write(row_of(minutes), 0, clock(minutes), hour_format if minutes % 60 == 0 else time_format)

        bouncing = free_bouncing(plan, settings)
        for start, end, activity in events:
            # Panels with a flight at the time, such as the first elite flight
            # warming up after the walkout, keep their own block, and so do
            # trampolines kept for free bouncing during the display's set-up.
            taken = {panels.index(f.panel) + 1 for f in plan.flights if f.warmup_start < end and start < f.end}
            taken |= {number for s, e, number in bouncing if s == start and e == end}
            # An end-of-day job in the organisers' own wording looks like set-down.
            label, colour = DAY_WIDE.get(activity, (activity, DAY_WIDE["Set-down"][1]))
            for first_col, last_col in _column_runs(columns, taken):
                text = f"{label}: {clock(start)} - {clock(end)}"
                if activity == "Display" and settings.display.clubs:
                    # The clubs in the display, in the display's own block.
                    text += "\n" + ", ".join(settings.display.clubs)
                size = _block_size(text, (end - start) // 5, 32 * (last_col - first_col + 1), 28)
                _merge(sheet, row_of(start), first_col, row_of(end) - 1, last_col, text,
                       formats.get(bold=True, font_size=size, bg_color=colour, align="center", valign="vcenter",
                                   border=2, text_wrap=True))

        for start, end, number in bouncing:
            _merge(sheet, row_of(start), number, row_of(end) - 1, number, "Free Bouncing",
                   formats.get(pattern=8, bg_color="#F2F2F2", fg_color="#F2F2F2", align="center",
                               valign="vcenter", font_color="#7F7F7F", border=1, font_size=12))

        if plan.flights:
            first, last = min(f.warmup_start for f in plan.flights), plan.last_end
            # Around the day-wide blocks, such as the lunch break, which run across it.
            for panel in plan.unused_trampolines:
                col = panels.index(panel) + 1
                for start, end in _gaps(first, last, [(s, e) for s, e, _ in events]):
                    _merge(sheet, row_of(start), col, row_of(end) - 1, col, "Free Bouncing",
                           formats.get(pattern=8, bg_color="#F2F2F2", fg_color="#F2F2F2", align="center",
                                       valign="vcenter", font_color="#7F7F7F", border=1, font_size=14))

        for flight in plan.flights:
            col = panels.index(flight.panel) + 1
            light, dark = panel_colours(flight.panel)
            label = flight.group.name + (f" Flight {flight.number}" if len(flight.group.flights) > 1 else "")
            warmup = f"{label} Warm-Up"
            size = _block_size(warmup, (flight.start - flight.warmup_start) // 5, 32, 11)
            _merge(sheet, row_of(flight.warmup_start), col, row_of(flight.start) - 1, col, warmup,
                   formats.get(bold=True, font_size=size, bg_color=light, align="center", valign="vcenter",
                               text_wrap=True, left=2, right=2, top=2))
            rows = (flight.end - flight.start) // 5
            per = f"{flight.minutes_per_competitor:.1f}".rstrip("0").rstrip(".")
            if rows <= 2:
                text = f"{label}  {clock(flight.start)}-{clock(flight.end)}"
            else:
                text = (f"{label}\n{clock(flight.start)} - {clock(flight.end)}\n"
                        f"{len(flight.entries)} competitors · {per} min each")
            _merge(sheet, row_of(flight.start), col, row_of(flight.end) - 1, col, text,
                   formats.get(bold=True, font_size=_block_size(text, rows, 32, 16), bg_color=dark, align="center",
                               valign="vcenter", text_wrap=True, left=2, right=2, bottom=2))
        row = row_of(day_end) + 1
        if after:
            row = _job_note(sheet, row, columns, after, formats)

        for group in plan.unplaced:
            _merge(sheet, row, 0, row, columns, f"Not Placed: {group.name} ({group.entry_count} competitors)",
                   formats.get(bg_color=EMPTY, bold=True, border=1))
            row += 1
        row += 2


def _job_note(sheet, row, columns, text, formats):
    """A note across the timetable for a job outside competition time. Returns the next row."""
    _merge(sheet, row, 1, row, columns, text, formats.get(italic=True, bold=True, align="center", valign="vcenter",
                                                          bg_color=DAY_WIDE["Set-down"][1], border=1))
    sheet.set_row(row, 24)
    return row + 1


# ---------------------------------------------------------------------------
# Judges
# ---------------------------------------------------------------------------

def _role_headers(places):
    """Column headings for a panel's places, in ROLE_COLUMNS order: CJP, Ex1, Ex2..."""
    places = sorted(places, key=lambda p: ROLE_COLUMNS.index(p.role))
    counts = {}
    for place in places:
        counts[place.role] = counts.get(place.role, 0) + 1
    seen = {}
    headers = []
    for place in places:
        seen[place.role] = seen.get(place.role, 0) + 1
        short = ROLE_SHORT[place.role]
        numbered = counts[place.role] > 1 and place.role in ("execution", "dd", "hd", "desync")
        headers.append(f"{short}{seen[place.role]}" if numbered else short)
    return places, headers


def _judges_sheet(book, timetable, judging, formats, display=None):
    sheet = book.add_worksheet("Judges")
    by_group = {}
    for place in judging.places:
        by_group.setdefault((place.day, id(place.group)), []).append(place)
    widest = max((len(places) for places in by_group.values()), default=11)
    last_col = max(widest + 1, 8)
    sheet.set_column(0, 0, 9)
    sheet.set_column(1, last_col, 18)
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)

    _merge(sheet, 0, 0, 0, last_col, "JUDGING PANELS", formats.bar(TITLE, 25))
    sheet.set_row(0, 40)

    row = 2
    sheet.write(row, 0, "Paid Lunches", formats.heading)
    row += 1
    for plan in timetable.days:
        if plan.flights:
            count = len(judging.judges_on(plan.day.name))
            sheet.write(row, 0, plan.day.name, formats.get(bold=True))
            sheet.write(row, 1, f"{count} people judging")
            row += 1

    row += 1
    sheet.write(row, 0, "Things to Check", formats.heading)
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
        checks.append(f"{len(other)} other place{'s are' if len(other) != 1 else ' is'} flagged in the Note rows.")
    if not checks:
        checks.append("Nothing to check: every place has a qualified judge.")
    for text in checks:
        _merge(sheet, row, 0, row, last_col, text, formats.get(text_wrap=True, valign="top"))
        sheet.set_row(row, 30)
        row += 1

    label = formats.get(italic=True, border=1, valign="top")
    for plan in timetable.days:
        groups = [places for (day, _), places in by_group.items() if day == plan.day.name]
        if not groups:
            continue
        row += 1
        _merge(sheet, row, 0, row, last_col, f"{day_title(plan.day).upper()} JUDGES PANELS", formats.bar(TITLE, 22))
        sheet.set_row(row, 34)
        row += 2
        for discipline, (section, colour) in SECTIONS.items():
            mine = sorted((places for places in groups if places[0].group.discipline == discipline),
                          key=lambda places: (places[0].start, places[0].panel.number))
            if not mine:
                continue
            _merge(sheet, row, 0, row, last_col, section, formats.bar(colour, 20, bold=False))
            sheet.set_row(row, 30)
            row += 2
            for places in mine:
                row = _panel_block(sheet, row, last_col, places, formats, label)
            row += 1

    if display is not None:
        row = _display_block(sheet, row + 1, last_col, display, formats, label)



def _judges_days_sheet(book, timetable, judging, formats):
    """Every judge's day: their panels, minutes, whether they get a break, and what they compete in."""
    sheet = book.add_worksheet("Judges' Days")
    headers = ["Day", "Name", "Club", "Panels", "Minutes", "Has a Break", "Competes In", "Judging"]
    for col, width in enumerate([11, 24, 16, 8, 9, 11, 30, 60]):
        sheet.set_column(col, col, width)
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)
    _merge(sheet, 0, 0, 0, len(headers) - 1, "EVERY JUDGE'S DAY", formats.bar(TITLE, 25))
    sheet.set_row(0, 40)
    row = 2
    for col, header in enumerate(headers):
        sheet.write(row, col, header, formats.header)
    sheet.freeze_panes(row + 1, 0)
    row += 1
    for judge in judge_rows(judging, timetable):
        values = [judge["Day"], judge["Name"], judge["Club"], judge["Panels"], judge["Minutes Judging"],
                  judge["Has a Break"], judge["Competes"] or "", judge["Roles"].replace("; ", "\n")]
        no_break = judge["Has a Break"] != "Yes"
        for col, value in enumerate(values):
            props = {"border": 1, "valign": "top", "text_wrap": col >= 6}
            if no_break and col == 5:
                props["bg_color"] = FLAG
            sheet.write(row, col, value, formats.get(**props))
        row += 1


def _display_block(sheet, row, last_col, display, formats, label):
    """The display's judges: the head judge, then the others, with blanks to fill in by hand. Returns the next row."""
    _merge(sheet, row, 0, row, last_col, f"{display.day.upper()} DISPLAY JUDGES", formats.bar(TITLE, 22))
    sheet.set_row(row, 34)
    row += 2
    if display.clubs:
        _merge(sheet, row, 0, row, last_col, f"Clubs in the Display: {', '.join(display.clubs)}",
               formats.get(text_wrap=True, valign="top"))
        row += 1
    sheet.write(row, 0, "", label)
    sheet.write(row + 1, 0, "Name", label)
    sheet.write(row + 2, 0, "Club", label)
    noted = any(p.note for p in display.places)
    if noted:
        sheet.write(row + 3, 0, "Note", label)
    for col, place in enumerate(display.places, start=1):
        person = place.person
        extra = {"bg_color": FLAG} if place.note else {}
        sheet.write(row, col, place.role, formats.get(bold=True, border=1))
        sheet.write(row + 1, col, person.label if person else "", formats.get(border=1, text_wrap=True, **extra))
        sheet.write(row + 2, col, person.club if person else "", formats.get(border=1, **extra))
        if noted:
            sheet.write(row + 3, col, place.note, formats.get(border=1, text_wrap=True, font_size=9, **extra))
    return row + (5 if noted else 4)


def _panel_block(sheet, row, last_col, places, formats, label):
    """One panel: a coloured bar, then the roles across with each judge's name and club. Returns the next row."""
    first = places[0]
    light, _ = panel_colours(first.panel)
    level = LEVEL_NAMES[first.group.judge_level]
    _merge(sheet, row, 0, row, last_col,
           f"{first.group.name}     {first.panel.name}     {clock(first.start)} - {clock(first.end)}     "
           f"Judges at {level} level",
           formats.get(font_size=14, bg_color=light, valign="vcenter", border=1))
    sheet.set_row(row, 24)
    places, headers = _role_headers(places)
    noted = any(p.note for p in places)
    sheet.write(row + 1, 0, "", label)
    sheet.write(row + 2, 0, "Name", label)
    sheet.write(row + 3, 0, "Club", label)
    if noted:
        sheet.write(row + 4, 0, "Note", label)
    for col, (place, header) in enumerate(zip(places, headers), start=1):
        colour = EMPTY if place.judge is None else FLAG if place.note else None
        extra = {"bg_color": colour} if colour else {}
        sheet.write(row + 1, col, header, formats.get(bold=True, border=1, text_wrap=True, valign="top"))
        sheet.write(row + 2, col, place.judge.name if place.judge else "Nobody available",
                    formats.get(border=1, valign="top", text_wrap=True, **extra))
        sheet.write(row + 3, col, place.judge.club if place.judge else "", formats.get(border=1, **extra))
        if noted:
            sheet.write(row + 4, col, place.note, formats.get(border=1, valign="top", text_wrap=True,
                                                               font_size=9, **extra))
    return row + (6 if noted else 5)


# ---------------------------------------------------------------------------
# Competitors
# ---------------------------------------------------------------------------

def _sort_name(name):
    """A name for sorting A to Z, with accents ignored: "Aäron" sorts as "Aaron"."""
    text = unicodedata.normalize("NFKD", name)
    return "".join(c for c in text if not unicodedata.combining(c)).casefold()


# Each card is #, Name, Club and a gap column.
CARD_WIDTHS = (4, 24, 14, 2)
CARDS_ACROSS = 5


def _scheduled(timetable):
    """(plan, flight) for every flight, in day and time order."""
    return [(plan, flight) for plan in timetable.days
            for flight in sorted(plan.flights, key=lambda f: (f.warmup_start, f.panel.kind != TRAMPOLINE,
                                                               f.panel.number))]


def _running_order_sheet(book, timetable, formats):
    """
    Each day's panels side by side, one column of cards per panel, with each
    flight group in the order it runs there and its competitors in competing
    order.
    """
    sheet = book.add_worksheet("Running Order")
    panels = venue_panels(timetable.settings)
    width = len(RUNNING_ORDER_WIDTHS)
    for column in range(len(panels)):
        for offset, size in enumerate(RUNNING_ORDER_WIDTHS):
            sheet.set_column(column * width + offset, column * width + offset, size)
    last_col = max(len(panels) * width - 2, 3)
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)
    _merge(sheet, 0, 0, 0, last_col, "RUNNING ORDER", formats.bar(TITLE, 25))
    sheet.set_row(0, 40)
    _merge(sheet, 1, 0, 1, last_col,
           "Each panel's flights in the order they run, with competitors in the order they compete. Everyone "
           "competes twice in their flight.", formats.note)
    row = 3
    for plan in timetable.days:
        if not plan.flights:
            continue
        _merge(sheet, row, 0, row, last_col, day_title(plan.day).upper(), formats.bar(TITLE, 20))
        sheet.set_row(row, 30)
        row += 2
        used = [p for p in panels if any(f.panel == p for f in plan.flights)]
        for panel in used:
            col = panels.index(panel) * width
            light, _ = panel_colours(panel)
            _merge(sheet, row, col, row, col + 2, panel.name.upper(), formats.bar(light, 14, border=2))
        bottom = row + 1
        for panel in used:
            col = panels.index(panel) * width
            mine = sorted((f for f in plan.flights if f.panel == panel), key=lambda f: f.warmup_start)
            groups = list(dict.fromkeys(id(f.group) for f in mine))
            card_row = row + 2
            for group_id in groups:
                group_flights = [f for f in mine if id(f.group) == group_id]
                card_row = _card(sheet, card_row, col, group_flights[0].group, group_flights, formats,
                                 wrap=False) + 1
            bottom = max(bottom, card_row)
        row = bottom + 1


def _class_order(entry):
    from .flight_groups import DISCIPLINE_ORDER
    from .levels import parse_class_name

    discipline = next((d for d in DISCIPLINE_ORDER if d == entry[0]), entry[0])
    level, category = parse_class_name(entry[0], entry[1])
    return (DISCIPLINE_ORDER.index(discipline) if discipline in DISCIPLINE_ORDER else 99, level or 99,
            category or "", entry[1])


def _classes_sheet(book, timetable, formats):
    """
    Every class, lowest level first, each with its day, panel and times and
    its competitors in competing order, so competitors can find themselves.
    """
    sheet = book.add_worksheet("Classes")
    for card in range(CARDS_ACROSS):
        for offset, width in enumerate(CARD_WIDTHS):
            sheet.set_column(card * len(CARD_WIDTHS) + offset, card * len(CARD_WIDTHS) + offset, width)
    last_col = CARDS_ACROSS * len(CARD_WIDTHS) - 2
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)
    _merge(sheet, 0, 0, 0, last_col, "CLASSES", formats.bar(TITLE, 25))
    sheet.set_row(0, 40)
    _merge(sheet, 1, 0, 1, last_col, "Every class, from the lowest level to the highest, with its competitors in "
                                     "the order they compete.", formats.note)
    classes = {}
    for plan, flight in _scheduled(timetable):
        for order, entry in enumerate(flight.entries, start=1):
            classes.setdefault((flight.group.discipline, entry.class_name), []).append((plan, flight, order, entry))
    row = 3
    for discipline, (section, colour) in SECTIONS.items():
        mine = sorted((key for key in classes if key[0] == discipline), key=_class_order)
        if not mine:
            continue
        _merge(sheet, row, 0, row, last_col, section, formats.bar(colour, 16))
        sheet.set_row(row, 26)
        row += 2
        for start in range(0, len(mine), CARDS_ACROSS):
            bottom = row
            for card, key in enumerate(mine[start:start + CARDS_ACROSS]):
                bottom = max(bottom, _class_card(sheet, row, card * len(CARD_WIDTHS), key[1], classes[key], formats))
            row = bottom + 1
        row += 1


def _class_card(sheet, row, col, class_name, places, formats):
    """One class's card: its name, then each flight it's in, with its competitors. Returns the row below it."""
    first_flight = places[0][1]
    light, dark = panel_colours(first_flight.panel)
    _merge(sheet, row, col, row, col + 2, class_name,
           formats.get(bold=True, bg_color=light, align="center", valign="vcenter", border=1, text_wrap=True))
    sheet.write(row + 1, col, "#", formats.get(bold=True, border=1))
    sheet.write(row + 1, col + 1, "Name", formats.get(bold=True, border=1))
    sheet.write(row + 1, col + 2, "Club", formats.get(bold=True, border=1))
    row += 2
    seen = []
    for plan, flight, order, entry in places:
        if flight not in seen:
            seen.append(flight)
            _merge(sheet, row, col, row, col + 2,
                   f"{plan.day.name}  ·  {flight.panel.name}  ·  {clock(flight.start)}-{clock(flight.end)}"
                   + (f"  ·  Flight {flight.number}" if len(flight.group.flights) > 1 else ""),
                   formats.get(bold=True, bg_color=dark, align="center", border=1, font_size=9, text_wrap=True))
            row += 1
        sheet.write(row, col, order, formats.get(align="right", left=1))
        sheet.write(row, col + 1, entry.name, formats.get(text_wrap=True))
        sheet.write(row, col + 2, entry.club, formats.get(right=1))
        row += 1
    for offset in range(3):
        sheet.write_blank(row, col + offset, None, formats.get(top=1))
    return row


def _a_to_z_sheet(book, timetable, formats):
    """Every competitor A to Z, with when and where they compete."""
    sheet = book.add_worksheet("Competitors A to Z")
    headers = ["Day", "Warm-Up", "Competing", "Name", "Club", "#", "Class", "Panel", "Flight Group"]
    widths = [11, 9, 13, 28, 18, 5, 26, 24, 40]
    for col, width in enumerate(widths):
        sheet.set_column(col, col, width)
    sheet.set_landscape()
    sheet.fit_to_pages(1, 0)
    last_col = len(headers) - 1
    _merge(sheet, 0, 0, 0, last_col, "COMPETITORS A TO Z", formats.bar(TITLE, 25))
    sheet.set_row(0, 40)
    row = 2
    for col, header in enumerate(headers):
        sheet.write(row, col, header, formats.header)
    sheet.freeze_panes(row + 1, 0)
    row += 1
    everyone = [(name, entry, plan, flight, order) for plan, flight in _scheduled(timetable)
                for order, entry in enumerate(flight.entries, start=1) for name in entry.names]
    for name, entry, plan, flight, order in sorted(everyone, key=lambda e: (_sort_name(e[0]), e[1].club,
                                                                             e[2].day.name, e[3].start)):
        values = [plan.day.name, clock(flight.warmup_start), f"{clock(flight.start)}-{clock(flight.end)}", name,
                  entry.club, order, entry.class_name, flight.panel.name,
                  f"{flight.group.name}, Flight {flight.number} of {len(flight.group.flights)}"]
        for col, value in enumerate(values):
            sheet.write(row, col, value, formats.get(border=1, align="center") if headers[col] == "#"
                        else formats.cell)
        row += 1


# Panels share rows on the Running Order, so names don't wrap there: a tall
# row in one panel's column would leave gaps in the others.
RUNNING_ORDER_WIDTHS = (4, 40, 16, 2)


def _card(sheet, row, col, group, flights, formats, wrap=True):
    """One flight group's card: its name, then each flight with its competitors. Returns the row below it."""
    light, dark = panel_colours(flights[0].panel)
    _merge(sheet, row, col, row, col + 2, group.name,
           formats.get(bold=True, bg_color=light, align="center", valign="vcenter", border=1, text_wrap=wrap))
    sheet.write(row + 1, col, "#", formats.get(bold=True, border=1))
    sheet.write(row + 1, col + 1, "Name", formats.get(bold=True, border=1))
    sheet.write(row + 1, col + 2, "Club", formats.get(bold=True, border=1))
    row += 2
    for flight in flights:
        _merge(sheet, row, col, row, col + 2,
               f"Flight {flight.number}  ·  {clock(flight.warmup_start)} Warm-Up  ·  "
               f"{clock(flight.start)}-{clock(flight.end)}",
               formats.get(bold=True, bg_color=dark, align="center", border=1, font_size=9))
        row += 1
        for order, entry in enumerate(flight.entries, start=1):
            sheet.write(row, col, order, formats.get(align="right", left=1))
            sheet.write(row, col + 1, entry.name, formats.get(text_wrap=True) if wrap else formats.get(font_size=10))
            sheet.write(row, col + 2, entry.club, formats.get(right=1))
            row += 1
        for offset in range(3):
            sheet.write_blank(row, col + offset, None, formats.get(top=1))
    return row


# ---------------------------------------------------------------------------
# Medals
# ---------------------------------------------------------------------------

MEDAL_HEADERS = ("Class", "Flight Group", "Entries", "Guests", *MEDALS, "Total")
MEDAL_WIDTHS = (24, 36, 9, 9, 9, 9, 9, 9)


def _ceremony(timetable):
    """"Sunday 16:15 - 16:45" for the medal ceremony, or None if it isn't on the timetable."""
    for plan in timetable.days:
        for start, end, activity in day_wide_events(plan, timetable.settings):
            if activity == "Medal ceremony":
                return f"{day_title(plan.day)} {clock(start)} - {clock(end)}"
    return None


def _medal_rules(medals):
    """The rules the medal count followed, in a sentence or two, for the top of the Medals sheet."""
    first = medals[0] if medals else None
    text = ("Each class gives gold, silver and bronze, or fewer if it has fewer than three entries. Merged classes "
            "still each get their own medals. Every synchro place needs two medals, one for each gymnast.")
    text += (" Guests count, and take medals." if first and first.guests_get_medals else " Guests don't count.")
    if first and first.closed_medals:
        if first.open_medals:
            text += (" Each class has two ceremonies, open (every club) and closed (only the closed clubs), and "
                     "both give medals.")
        else:
            text += " Medals go to the closed results: only the closed clubs can medal."
    elif first and any(m.closed_entries for m in medals):
        text += " Only the open results get medals."
    return text


def _medals_sheet(book, medals, formats, ceremony=None):
    sheet = book.add_worksheet("Medals")
    closed = any(m.closed_medals for m in medals)
    headers = list(MEDAL_HEADERS)
    widths = list(MEDAL_WIDTHS)
    if closed:
        headers.insert(4, "Closed Entries")
        widths.insert(4, 9)
    for col, width in enumerate(widths):
        sheet.set_column(col, col, width)
    last_col = len(headers) - 1
    first_medal = headers.index(MEDALS[0])
    sheet.fit_to_pages(1, 0)
    _merge(sheet, 0, 0, 0, last_col, "MEDALS", formats.bar(TITLE, 25))
    sheet.set_row(0, 40)
    _merge(sheet, 1, 0, 1, last_col, _medal_rules(medals), formats.note)
    sheet.set_row(1, 45)

    days = list(dict.fromkeys(m.day for m in medals))
    number = formats.get(border=1, align="center")
    bold_number = formats.get(border=1, align="center", bold=True)

    def medal_headers(row, first_label):
        _merge(sheet, row, 0, row, first_medal - 1, first_label, formats.header)
        for col, header in enumerate(headers[first_medal:], start=first_medal):
            sheet.write(row, col, header, formats.get(bold=True, border=1, align="center",
                                                      bg_color=MEDAL_COLOURS[header]))

    def totals_row(row, label, chosen, bold=False):
        _merge(sheet, row, 0, row, first_medal - 1, label, formats.get(border=1, bold=bold))
        totals = medal_totals(chosen)
        for col, header in enumerate(headers[first_medal:], start=first_medal):
            sheet.write(row, col, totals[header], bold_number if bold else number)

    row = 3
    if ceremony:
        sheet.write(row, 0, "Medal Ceremony", formats.heading)
        sheet.write(row, 1, f"{ceremony}, straight after set-down", formats.get(bold=True))
        row += 2
    sheet.write(row, 0, "Medals to Order", formats.heading)
    row += 1
    medal_headers(row, "Day")
    row += 1
    for day in days:
        totals_row(row, day, [m for m in medals if m.day == day])
        row += 1
    if len(days) != 1:
        totals_row(row, "All Days", medals, bold=True)
        row += 1

    for day in days:
        row += 1
        _merge(sheet, row, 0, row, last_col, f"{day.upper()} MEDALS", formats.bar(TITLE, 20))
        sheet.set_row(row, 30)
        row += 1
        for discipline, (section, colour) in SECTIONS.items():
            mine = [m for m in medals if m.day == day and m.discipline == discipline]
            if not mine:
                continue
            row += 1
            _merge(sheet, row, 0, row, last_col, section, formats.bar(colour, 14))
            sheet.set_row(row, 22)
            row += 1
            for col, header in enumerate(headers):
                sheet.write(row, col, header, formats.get(bold=True, border=1, align="center",
                                                          bg_color=MEDAL_COLOURS.get(header, GREY)))
            row += 1
            for m in mine:
                sheet.write(row, 0, m.class_name, formats.cell)
                sheet.write(row, 1, m.flight_group, formats.get(border=1, valign="top", text_wrap=True))
                sheet.write(row, 2, m.entries, number)
                sheet.write(row, 3, m.guests or "", number)
                if closed:
                    sheet.write(row, 4, m.closed_entries, number)
                for col, medal in enumerate(MEDALS, start=first_medal):
                    sheet.write(row, col, m.count(medal) or "", number)
                sheet.write(row, last_col, m.total, bold_number)
                row += 1
            totals_row(row, f"{section if section == 'DMT' else section.title()} Total", mine, bold=True)
            row += 1
