"""
"Do we have enough judges?": a report written before any scheduling.

For every class it counts the judges who could fill each role on its panel,
and flags roles that are short. It also lists every judge with what they can
do, and anything in the judge file the organisers should check.

The counts are the most that could ever be available: a judge counted for one
class may be needed elsewhere at the same time, and anyone who competes is
busy while their own flight warms up and competes. Expect judges to be
reused many times, so a role with few spare judges is normal.
"""

import math
from dataclasses import dataclass, field

import pandas as pd

from .levels import LEVEL_NAMES
from .settings import ANYONE, OPEN_ROLES, PANEL_ROLES, PROFILE_ROLES, Settings

# Roles with a level, which a judge one level below could fill as a last resort.
LEVELLED_PANEL_ROLES = ("cjp", "dd", "execution")

OK, NO_SPARE, SHORT = "OK", "No spare", "Short"

DISCIPLINE_NAMES = {
    "TRI": "Trampoline", "DMT": "Double-Mini", "TUM": "Tumbling", "TRS": "Synchro",
}
DISCIPLINE_ORDER = ("TRI", "TRS", "DMT", "TUM")


@dataclass
class ClassNeeds:
    """One class and the panel it needs."""

    discipline: str
    class_name: str
    level: int | None
    judge_level: int
    entries: int
    flights: int
    panel: dict
    competitors: set = field(default_factory=set)  # person keys, who can't judge it


@dataclass
class RoleCount:
    """How many judges could fill one role for one class."""

    needs: ClassNeeds
    role: str
    needed: int
    qualified: list
    one_level_below: list

    @property
    def status(self):
        if len(self.qualified) < self.needed:
            return SHORT
        if len(self.qualified) == self.needed:
            return NO_SPARE
        return OK


@dataclass
class JudgingReport:
    settings: Settings
    classes: list
    role_counts: list
    judges: list  # Person, in the order of the judge file
    checks: list  # (issue, name, club, detail)

    @property
    def shortages(self):
        return [count for count in self.role_counts if count.status == SHORT]

    def available_judges(self, day):
        return [p for p in self.judges if p.judging.available_on(day)]


def flight_count(entries, flight_settings):
    """The number of flights a class of `entries` is split into, before any merging."""
    if entries <= flight_settings.single_flight_limit:
        return 1
    return math.ceil(entries / flight_settings.max_flight_size)


def class_needs(people, settings):
    """Every class in the competition with the panel it needs, in discipline and level order."""
    classes = {}
    entry_ids = {}
    for person in people.values():
        for entry in person.entries:
            key = (entry.discipline, entry.class_name)
            if key not in classes:
                classes[key] = ClassNeeds(
                    discipline=entry.discipline,
                    class_name=entry.class_name,
                    level=entry.level,
                    judge_level=entry.judge_level,
                    entries=0,
                    flights=0,
                    panel=settings.judging.panel_for(entry.discipline, entry.level),
                )
                entry_ids[key] = set()
            classes[key].competitors.add(person.key)
            entry_ids[key].add(entry.entry_id)  # A synchro pair is one entry.

    for key, needs in classes.items():
        needs.entries = len(entry_ids[key])
        needs.flights = flight_count(needs.entries, settings.flights)

    def order(needs):
        return (DISCIPLINE_ORDER.index(needs.discipline) if needs.discipline in DISCIPLINE_ORDER else 99,
                needs.level if needs.level is not None else 99, needs.class_name)

    return sorted(classes.values(), key=order)


def can_fill(person, role, discipline, level, settings):
    """Whether `person` could take panel `role` on a class of `discipline` needing judges of `level`."""
    if role in OPEN_ROLES and settings.judging.open_roles.get(role) == ANYONE:
        return True
    return person.judging.can_judge(PROFILE_ROLES[role], discipline, level)


def available_any_day(person, settings):
    return any(person.judging.available_on(day) for day in settings.day_names)


def build_judging_report(people, settings=None):
    """Count the judges who could fill every role of every class."""
    settings = settings or Settings()
    judges = [p for p in people.values() if p.judging is not None]
    available = [p for p in judges if available_any_day(p, settings)]
    classes = class_needs(people, settings)

    role_counts = []
    for needs in classes:
        candidates = [p for p in available if p.key not in needs.competitors]
        for role, needed in needs.panel.items():
            if needed == 0:
                continue
            qualified = [p for p in candidates
                         if can_fill(p, role, needs.discipline, needs.judge_level, settings)]
            below = []
            if role in LEVELLED_PANEL_ROLES and needs.judge_level > 1:
                below = [p for p in candidates if p not in qualified
                         and can_fill(p, role, needs.discipline, needs.judge_level - 1, settings)]
            role_counts.append(RoleCount(needs, role, needed, qualified, below))

    return JudgingReport(settings, classes, role_counts, judges, _checks(people, judges, classes, settings))


def _checks(people, judges, classes, settings):
    """Things in the files or settings the organisers should look at."""
    checks = []
    venue = settings.venue
    disciplines = {needs.discipline for needs in classes}
    if disciplines & {"TRI", "TRS"} and venue.trampolines == 0:
        checks.append(("No trampolines", "", "", "There are trampoline or synchro entries but [venue] trampolines is 0"))
    if "DMT" in disciplines and venue.dmt_panels == 0:
        checks.append(("No DMT panel", "", "", "There are DMT entries but [venue] dmt_panels is 0"))
    if "TUM" in disciplines and venue.tumbling_panels == 0:
        checks.append(("No tumbling panel", "", "", "There are tumbling entries but [venue] tumbling_panels is 0"))

    for person in judges:
        if not person.judging.availability_is_clear:
            checks.append(("Availability unclear", person.name, person.club,
                           f"Availability is {person.judging.availability or 'blank'!r}. Counted as available every day"))
        elif not available_any_day(person, settings):
            checks.append(("Not available on any competition day", person.name, person.club,
                           f"Availability is {person.judging.availability!r}"))

    competitors_without_judging = sum(1 for p in people.values() if p.is_competing and p.judging is None)
    if competitors_without_judging:
        checks.append(("Competitors not in the judge file", "", "",
                       f"{competitors_without_judging} competitors can't be used as judges. See 08_Match_Report.csv"))
    return checks


def peak_people_needed(report):
    """
    The most people needed on panels at one time, if every panel runs at once.

    Trampolines are counted with the largest trampoline or synchro panel,
    and DMT and tumbling panels with their own panel, for the disciplines
    that have entries.
    """
    venue = report.settings.venue
    largest = {}
    for needs in report.classes:
        size = sum(needs.panel.values())
        group = "trampoline" if needs.discipline in ("TRI", "TRS") else needs.discipline
        largest[group] = max(largest.get(group, 0), size)
    return (largest.get("trampoline", 0) * venue.trampolines
            + largest.get("DMT", 0) * venue.dmt_panels
            + largest.get("TUM", 0) * venue.tumbling_panels)


def _yes(value):
    return "Yes" if value else ""


def _level(value):
    return LEVEL_NAMES.get(value, "") if value else ""


def write_judging_report(path, report):
    """Write the report to a formatted Excel workbook: Summary, By Class, Judges and Checks."""
    with pd.ExcelWriter(path, engine="xlsxwriter") as writer:
        formats = _formats(writer.book)
        _write_summary(writer, report, formats)
        _write_by_class(writer, report, formats)
        _write_judges(writer, report, formats)
        _write_checks(writer, report, formats)


def _formats(workbook):
    blue = "#D9E1F2"
    return {
        "title": workbook.add_format({"bold": True, "font_size": 16, "bg_color": blue, "border": 2,
                                      "valign": "vcenter"}),
        "heading": workbook.add_format({"bold": True, "font_size": 12, "bottom": 2}),
        "header": workbook.add_format({"bold": True, "bg_color": blue, "border": 1, "align": "center",
                                       "valign": "vcenter", "text_wrap": True}),
        "cell": workbook.add_format({"border": 1, "valign": "top"}),
        "wrap": workbook.add_format({"border": 1, "valign": "top", "text_wrap": True}),
        "number": workbook.add_format({"border": 1, "align": "center", "valign": "top"}),
        "label": workbook.add_format({"bold": True}),
        "note": workbook.add_format({"italic": True, "font_color": "#595959", "text_wrap": True,
                                     "valign": "top"}),
        OK: workbook.add_format({"border": 1, "align": "center", "valign": "top", "bg_color": "#C6EFCE",
                                 "font_color": "#006100"}),
        NO_SPARE: workbook.add_format({"border": 1, "align": "center", "valign": "top", "bg_color": "#FFEB9C",
                                       "font_color": "#9C5700"}),
        SHORT: workbook.add_format({"border": 1, "align": "center", "valign": "top", "bg_color": "#FFC7CE",
                                    "font_color": "#9C0006", "bold": True}),
    }


def _table(sheet, row, headers, rows, formats, widths, cell_formats=None):
    """Write a table with a header row. Returns the row after it."""
    for col, header in enumerate(headers):
        sheet.write(row, col, header, formats["header"])
    for r, values in enumerate(rows, start=row + 1):
        for col, value in enumerate(values):
            fmt = (cell_formats or {}).get(col, formats["cell"])
            if callable(fmt):
                fmt = fmt(value)
            sheet.write(r, col, "" if value is None else value, fmt)
    for col, width in enumerate(widths):
        sheet.set_column(col, col, width)
    return row + len(rows) + 2


def _write_summary(writer, report, formats):
    sheet = writer.book.add_worksheet("Summary")
    settings = report.settings
    venue = settings.venue
    sheet.merge_range(0, 0, 1, 5, "DO WE HAVE ENOUGH JUDGES?", formats["title"])
    sheet.merge_range(2, 0, 2, 5,
                      "Counts are the most judges that could be available. Someone counted for one class may "
                      "be needed elsewhere at the same time, and competitors can't judge while their own flight "
                      "warms up or competes.", formats["note"])
    sheet.set_row(2, 45)

    row = 4
    sheet.write(row, 0, "Competition", formats["heading"])
    row += 1
    panels = [f"{venue.trampolines} trampoline{'s' if venue.trampolines != 1 else ''}"]
    if venue.ultimates:
        panels.append(f"Ultimate: {', '.join(f'Trampoline {n}' for n in venue.ultimates)}")
    if venue.dmt_panels:
        panels.append(f"{venue.dmt_panels} DMT")
    if venue.tumbling_panels:
        panels.append(f"{venue.tumbling_panels} tumbling")
    entries = sum(needs.entries for needs in report.classes)
    for label, value in [
        ("Days", ", ".join(f"{d.name} {d.start}-{d.end}" for d in settings.days)),
        ("Panels", "; ".join(panels)),
        ("Classes", len(report.classes)),
        ("Entries", entries),
        ("People in the judge file", len(report.judges)),
        ("Most people needed on panels at once", peak_people_needed(report)),
    ]:
        sheet.write(row, 0, label, formats["label"])
        sheet.write(row, 1, value)
        row += 1

    row += 1
    sheet.write(row, 0, "Judges available each day", formats["heading"])
    row += 1
    row = _table(sheet, row, ["Day", "Available"],
                 [(day, len(report.available_judges(day))) for day in settings.day_names],
                 formats, [], {1: formats["number"]})

    sheet.write(row, 0, "Judges who could fill each role, per discipline", formats["heading"])
    row += 1
    disciplines = [d for d in DISCIPLINE_ORDER if any(n.discipline == d for n in report.classes)]
    roles = [r for r in PANEL_ROLES if any(c.role == r for c in report.role_counts)]
    rows = []
    for role in roles:
        values = [PANEL_ROLES[role]]
        for discipline in disciplines:
            counts = [c for c in report.role_counts if c.role == role and c.needs.discipline == discipline]
            values.append(f"{min(len(c.qualified) for c in counts)}-{max(len(c.qualified) for c in counts)}"
                          if counts else "")
        rows.append(values)
    sheet.write(row - 1, 3, "Range across the discipline's classes, lowest to highest", formats["note"])
    row = _table(sheet, row, ["Role", *(DISCIPLINE_NAMES[d] for d in disciplines)], rows, formats, [],
                 {col: formats["number"] for col in range(1, len(disciplines) + 1)})

    sheet.write(row, 0, "Shortages", formats["heading"])
    row += 1
    if report.shortages:
        rows = [(c.needs.class_name, PANEL_ROLES[c.role], c.needed, len(c.qualified), len(c.one_level_below))
                for c in report.shortages]
        row = _table(sheet, row, ["Class", "Role", "Needed", "Qualified", "One level below"], rows,
                     formats, [], {2: formats["number"], 3: formats[SHORT], 4: formats["number"]})
    else:
        sheet.write(row, 0, "None. Every role in every class has enough qualified judges.")
        row += 2

    if report.checks:
        sheet.write(row, 0, f"{len(report.checks)} things to check: see the Checks sheet.", formats["label"])

    sheet.set_column(0, 0, 36)
    sheet.set_column(1, 1, 22)
    sheet.set_column(2, 5, 14)


def _write_by_class(writer, report, formats):
    sheet = writer.book.add_worksheet("By Class")
    headers = ["Discipline", "Class", "Entries", "Flights", "Judge level needed", "Role", "Needed",
               "Qualified", "Status", "One level below", "Qualified judges"]
    rows = []
    for count in report.role_counts:
        needs = count.needs
        rows.append((
            DISCIPLINE_NAMES.get(needs.discipline, needs.discipline), needs.class_name, needs.entries,
            needs.flights, LEVEL_NAMES[needs.judge_level], PANEL_ROLES[count.role], count.needed,
            len(count.qualified), count.status,
            len(count.one_level_below) if count.role in LEVELLED_PANEL_ROLES and needs.judge_level > 1 else None,
            ", ".join(p.name for p in count.qualified)
            if count.role not in OPEN_ROLES or report.settings.judging.open_roles.get(count.role) != ANYONE
            else "Anyone",
        ))
    _table(sheet, 0, headers, rows, formats, [13, 26, 9, 9, 13, 19, 9, 10, 10, 10, 80], {
        2: formats["number"], 3: formats["number"], 6: formats["number"], 7: formats["number"],
        8: lambda status: formats[status], 9: formats["number"], 10: formats["wrap"],
    })
    sheet.freeze_panes(1, 2)
    sheet.autofilter(0, 0, len(rows), len(headers) - 1)


def _write_judges(writer, report, formats):
    sheet = writer.book.add_worksheet("Judges")
    days = report.settings.day_names
    headers = ["Name", "Club", "Competes in", "Availability", *days, "CJP", "DD", "Execution", "HD",
               "Time of Flight", "Desync", "Marshal", "Manual Scorekeeper", "Digital Scorekeeper",
               "DMT", "Tumbling", "Preferred role", "Classes they could judge"]
    rows = []
    for person in report.judges:
        j = person.judging
        could_judge = sum(1 for needs in report.classes
                          if person.key not in needs.competitors
                          and any(can_fill(person, role, needs.discipline, needs.judge_level, report.settings)
                                  for role in LEVELLED_PANEL_ROLES if needs.panel.get(role)))
        rows.append((
            person.name, person.club, "; ".join(e.class_name for e in person.entries) or None,
            j.availability, *(_yes(j.available_on(day)) for day in days),
            _level(j.chair), _level(j.difficulty), _level(j.execution), _yes(j.hd), _yes(j.time_of_flight),
            _yes(j.synchro), _yes(j.marshal), _yes(j.manual_scorekeeper), _yes(j.digital_scorekeeper),
            _yes(j.dmt), _yes(j.tum), j.preferred_role, could_judge,
        ))
    widths = [24, 18, 34, 20, *([10] * len(days)), 12, 12, 12, 7, 9, 8, 9, 12, 12, 7, 9, 12, 12]
    centre = {col: formats["number"] for col in range(4, len(headers))}
    _table(sheet, 0, headers, rows, formats, widths, centre)
    sheet.write(len(rows) + 2, 0, "Classes they could judge: classes, other than their own, where they are "
                "qualified as CJP, DD or Execution.", formats["note"])
    sheet.set_row(0, 30)
    sheet.freeze_panes(1, 1)
    sheet.autofilter(0, 0, len(rows), len(headers) - 1)


def _write_checks(writer, report, formats):
    sheet = writer.book.add_worksheet("Checks")
    rows = report.checks or [("Nothing to check", "", "", "")]
    _table(sheet, 0, ["Issue", "Name", "Club", "Detail"], rows, formats, [34, 24, 18, 80],
           {3: formats["wrap"]})
