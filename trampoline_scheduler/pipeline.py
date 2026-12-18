"""
Run every step, in order, writing the numbered files described in
data/Programme_Processes_for_Files.md.

Each step starts from the file the previous step saved, as the notebook
did, so any file can be opened and checked on its own.
"""

import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .display import choose_display_judges, display_rows
from .export import write_competitor_workbook
from .flights import assign_flights
from .flight_groups import build_flight_groups, flight_table
from .judging import PREFERENCES_FILE, assign_judges, day_rater, day_staffing, judge_rows, load_preferences, panel_rows
from .judging_report import build_judging_report, write_judging_report
from .load import apply_competitor_types, duplicate_rows, read_csv, read_trampoline_export, write_csv
from .medals import count_medals, medal_rows, medal_totals
from .organise import organise_by_discipline
from .people import build_people, people_table
from .settings import load_settings
from .timetable import build_timetable, clock, timetable_rows
from .workbook import write_competition_workbook

logger = logging.getLogger(__name__)

COMPETITORS_EXPORT = "TrampOnline_Sample_Competitors_Not_Encoded.xls"
JUDGES_EXPORT = "TrampOnline_Sample_Judges_Not_Encoded.xls"

OUTPUT_FILES = {
    "competitors": "01_TrampOnline_Sample_Competitors.csv",
    "judges": "02_TrampOnline_Sample_Judges.csv",
    "typed": "03_Updated_Sample_TrampOnline_Data.csv",
    "organised": "04_Organised_Sample_TrampOnline_Data.csv",
    "workbook": "05_Grouped_Competitors_by_Discipline.xlsx",
    "flights": "06_Organised_Sample_TrampOnline_Data_with_Flights.csv",
    "people": "07_People.csv",
    "match_report": "08_Match_Report.csv",
    "judging_report": "09_Judging_Report.xlsx",
    "flight_groups": "10_Flights.csv",
    "timetable": "11_Timetable.csv",
    "judging_panels": "12_Judging_Panels.csv",
    "judge_days": "13_Judges.csv",
    "competition_workbook": "14_Competition_Workbook.xlsx",
    "medals": "15_Medals.csv",
    "display_judges": "16_Display_Judges.csv",
}


@dataclass
class PipelineResult:
    output_dir: Path
    people: dict
    match_report: object
    judging_report: object = None
    timetable: object = None
    judging: object = None
    medals: object = None
    display: object = None  # display.DisplayPanel, or None with no display.

    def path(self, name):
        return self.output_dir / OUTPUT_FILES[name]


def _prepare(data_dir, out, competitors_file, judges_file, settings):
    """Files 01 to 06. Returns the competitors with flights, and the judges, as build_people takes them."""
    # 01 and 02: read the exports and repair broken accents.
    write_csv(read_trampoline_export(data_dir / competitors_file), out["competitors"])
    write_csv(read_trampoline_export(data_dir / judges_file), out["judges"])

    # 03: give the competitor columns sensible types.
    typed = apply_competitor_types(read_csv(out["competitors"]))
    duplicates = duplicate_rows(typed)
    if not duplicates.empty:
        logger.warning("Found %d exactly duplicated competitor rows:\n%s",
                       len(duplicates), duplicates.to_string())
    write_csv(typed, out["typed"])

    # 04: sort by discipline, level, category, name and club.
    organised, by_discipline = organise_by_discipline(read_csv(out["typed"]))
    write_csv(organised, out["organised"])

    # 05: the formatted competitor list.
    write_competitor_workbook(out["workbook"], by_discipline, settings.flights)

    # 06: every competitor's flight number.
    with_flights = assign_flights(read_csv(out["organised"]), by_discipline, settings.flights)
    write_csv(with_flights, out["flights"])
    return read_csv(out["flights"]), read_csv(out["judges"])


def below_level_summary(groups, people, settings, preferences, timetable, judging):
    """
    A short comparison, with only judges at the level needed, of what
    allowing judges below it would give: empty places, places a level or more
    below, people judging, and each day's finishing time.
    """
    import copy
    from dataclasses import replace

    allowed = replace(settings, judging=replace(settings.judging, allow_below_level=True))
    other_groups = copy.deepcopy(groups)  # Planning reorders flights, so the real ones are left alone.
    other_timetable = build_timetable(other_groups, allowed, rate=day_rater(people, allowed, preferences),
                                      staffing=day_staffing(people, allowed))
    other = assign_judges(other_timetable, people, preferences)

    def describe(plan, judged):
        below = sum(1 for p in judged.places if p.levels_below)
        days = [f"{d.day.name} finishes competing at {clock(d.last_end)}" for d in plan.days if d.flights]
        people_judging = sum(len(judged.judges_on(d.day.name)) for d in plan.days if d.flights)
        return (f"{len(judged.unfilled)} empty place{'s' if len(judged.unfilled) != 1 else ''}, {below} with a "
                f"judge below the level needed, {people_judging} people judging, {', '.join(days)}")

    return (f"Only judges at the level needed: {describe(timetable, judging)}. Allowing judges below it: "
            f"{describe(other_timetable, other)}")


def read_files(data_dir, competitors_file, judges_file, settings=None):
    """
    The two exports read as the pipeline reads them, ready for build_people,
    without keeping any files: (competitors, judges) data frames.
    """
    import tempfile

    settings = settings or load_settings()
    with tempfile.TemporaryDirectory(prefix="trampoline_scheduler_") as folder:
        out = {name: Path(folder) / file_name for name, file_name in OUTPUT_FILES.items()}
        return _prepare(Path(data_dir), out, competitors_file, judges_file, settings)


def run(data_dir="data", output_dir=None,
        competitors_file=COMPETITORS_EXPORT, judges_file=JUDGES_EXPORT, settings=None,
        preferences_file=None, preferences=None, links=None):
    """
    Run the whole pipeline. Outputs go to data_dir/created_files unless
    output_dir is given. `settings` defaults to config/competition.toml.
    Organiser preferences are `preferences`, or read from `preferences_file`,
    or from data_dir/judge_preferences.csv (or .xlsx) if it exists. `links`
    changes who is who: {judge id: person key, or None}, as in build_people.
    """
    settings = settings or load_settings()
    data_dir = Path(data_dir)
    output_dir = Path(output_dir) if output_dir else data_dir / "created_files"
    output_dir.mkdir(parents=True, exist_ok=True)
    out = {name: output_dir / file_name for name, file_name in OUTPUT_FILES.items()}

    competitors, judges = _prepare(data_dir, out, competitors_file, judges_file, settings)

    # 07 and 08: one row per person, and anything that couldn't be matched.
    people, report = build_people(competitors, judges, settings, links)
    write_csv(people_table(people), out["people"])
    write_csv(pd.DataFrame(report.rows(), columns=["Issue", "Name", "Club", "Detail"]),
              out["match_report"])
    if not report.is_clean:
        logger.warning("%d records need checking. See %s.", len(report.rows()), out["match_report"].name)
    for name, club, detail in report.synchro_levels_apart:
        logger.warning("Check this synchro gymnast: %s (%s): %s.", name, club, detail)

    # 09: do we have enough judges? Counted for each flight group: a class, or
    # small classes merged into one flight.
    groups = build_flight_groups(people, settings)
    judging_report = build_judging_report(people, settings, groups)
    write_judging_report(out["judging_report"], judging_report)
    if judging_report.shortages:
        logger.warning("%d class roles are short of qualified judges. See %s.",
                       len(judging_report.shortages), out["judging_report"].name)

    # 11: the timetable, chosen with its judging panels in mind.
    if preferences is None:
        if preferences_file is None:
            found = [data_dir / name for name in (PREFERENCES_FILE, "judge_preferences.xlsx")
                     if (data_dir / name).exists()]
            preferences_file = found[0] if found else None
        preferences = load_preferences(preferences_file)
    timetable = build_timetable(groups, settings, rate=day_rater(people, settings, preferences),
                                staffing=day_staffing(people, settings))
    write_csv(pd.DataFrame(timetable_rows(timetable)), out["timetable"])
    for plan in timetable.days:
        if plan.flights:
            logger.info("%s: %d flights on %d trampolines, finishing at %s, about %.1f minutes per competitor.",
                        plan.day.name, len(plan.flights), plan.trampolines_used, clock(plan.last_end),
                        settings.flights.minutes_per_competitor * plan.stretch)
    for issue, detail in timetable.notes:
        logger.warning("%s: %s", issue, detail)

    # 12 and 13: the judging panels, and everyone judging each day. Competitors
    # who judge later move to the front of their flight, so 10 is written after.
    judging = assign_judges(timetable, people, preferences)
    if not settings.judging.allow_below_level:
        # What allowing judges below the level needed would have given, for the organisers to compare.
        timetable.notes.append(("Judges below their level", below_level_summary(
            groups, people, settings, preferences, timetable, judging)))
    write_csv(pd.DataFrame(panel_rows(judging)), out["judging_panels"])
    write_csv(pd.DataFrame(judge_rows(judging, timetable),
                           columns=["Day", "Name", "Club", "Panels", "Roles", "Minutes Judging",
                                    "Has a Break", "Competes"]), out["judge_days"])
    for plan in timetable.days:
        if plan.flights:
            logger.info("%s: %d people judging (paid lunches).", plan.day.name, len(judging.judges_on(plan.day.name)))
    for issue, detail in judging.notes:
        logger.warning("%s: %s", issue, detail)

    # 10: every flight, with merged flights, in competing order.
    write_csv(pd.DataFrame(flight_table(groups)), out["flight_groups"])

    # 15: the medals each class needs. Written before 14, which shows them too.
    medals = count_medals(timetable, people)
    write_csv(pd.DataFrame(medal_rows(medals)), out["medals"])
    totals = medal_totals(medals)
    logger.info("Medals to order: %d gold, %d silver and %d bronze, %d in all.",
                totals["Gold"], totals["Silver"], totals["Bronze"], totals["Total"])

    # 16: the display's judges, if there's a display. A separate panel.
    display = choose_display_judges(people, settings)
    if display is not None:
        write_csv(pd.DataFrame(display_rows(display), columns=["Day", "Role", "Name", "Club", "Competes in",
                                                                "Judges up to", "Note"]), out["display_judges"])
        for issue, detail in display.notes:
            logger.warning("%s: %s", issue, detail)
        timetable.notes += display.notes  # Shown in Things to check.

    # 14: the competition workbook: timetable, judges, competitors and medals.
    write_competition_workbook(out["competition_workbook"], timetable, judging, medals, display)

    return PipelineResult(output_dir=output_dir, people=people, match_report=report,
                          judging_report=judging_report, timetable=timetable, judging=judging,
                          medals=medals, display=display)
