"""
What the app does, apart from drawing the page: turning the form into
settings, and running the scheduler on uploaded files.

Everything runs on this computer. Uploaded files are written to a temporary
folder that is deleted as soon as the run is over, and the results are kept
in memory for downloading.
"""

import copy
import io
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .medals import medal_totals
from .people import build_people
from .pipeline import OUTPUT_FILES, read_files, run
from .preferences import can_judge_summary, preferences_from_frame
from .settings import (
    SETDOWN_DURING, SETDOWN_KINDS, SETUP_DURING, WEEKDAYS, DaySettings, day_title, read_settings_data,
    settings_from_data, setup_choice,
)
from .timetable import clock, day_wide_events

# The files offered on their own, in this order. Everything is in the zip.
MAIN_DOWNLOADS = ("competition_workbook", "judging_report", "match_report")
DOWNLOAD_LABELS = {
    "competition_workbook": "Competition workbook",
    "judging_report": "Judging report",
    "match_report": "Match report",
}


MAX_DAYS = len(WEEKDAYS)
# The usual hours of any competition day (agreed 18 December 2026).
DAY_START, DAY_END = "09:00", "17:00"
# Lengths offered for set-up and end-of-day jobs, up to 3 hours.
JOB_MINUTES = list(range(5, 185, 5))


def default_weekdays(count):
    """
    The usual days for a competition of `count` days: Saturday for one day,
    then working back from Sunday: Saturday and Sunday, Friday to Sunday...
    """
    if count == 1:
        return ["Saturday"]
    return list(WEEKDAYS[-count:])


def weekdays_from(first, count):
    """`count` days in a row starting with `first`, going round the week."""
    start = WEEKDAYS.index(first)
    return [WEEKDAYS[(start + i) % 7] for i in range(count)]


def form_defaults(data=None):
    """
    The form's starting values, from config/competition.toml (or `data`),
    falling back to the defaults the scheduler uses.
    """
    data = read_settings_data() if data is None else data
    timings, venue, flights = data.get("timings", {}), data.get("venue", {}), data.get("flights", {})
    competition = data.get("competition", {})
    days_data = data.get("days") or [{"name": "Saturday", "start": DAY_START, "end": DAY_END}]
    days, previous = [], None
    for day in days_data:
        settings_day = DaySettings(setup=day.get("setup"), setdown=bool(day.get("setdown")))
        end_of_day = None
        if day.get("setdown") and day is not days_data[-1]:
            end_of_day = {"kind": day.get("setdown_kind", "full"),
                          "label": day.get("setdown_label") or SETDOWN_KINDS[day.get("setdown_kind", "full")],
                          "when": day.get("setdown_when", SETDOWN_DURING),
                          "minutes": day.get("setdown_minutes", timings.get("setdown_minutes", 15))}
        days.append({"name": day.get("name", ""), "start": day.get("start", DAY_START),
                     "end": day.get("end", DAY_END), "has_break": day.get("has_break", True),
                     "break_start": day.get("break_start"),
                     "setup": setup_choice(settings_day, previous),
                     "setup_minutes": day.get("setup_minutes", timings.get("setup_minutes", 30)),
                     "end_of_day": end_of_day})
        previous = settings_day
    return {
        "days": days,
        "first_date": competition.get("first_date"),
        "days_not_consecutive": bool(competition.get("days_not_consecutive", False)),
        "trampolines": venue.get("trampolines", 3),
        "ultimates": list(venue.get("ultimates", [1])),
        "dmt_panels": venue.get("dmt_panels", 1),
        "tumbling_panels": venue.get("tumbling_panels", 1),
        "break_minutes": timings.get("break_minutes", 60),
        "elite_walkout_minutes": timings.get("elite_walkout_minutes", 5),
        "setdown_minutes": timings.get("setdown_minutes", 15),
        "medal_ceremony_minutes": timings.get("medal_ceremony_minutes", 30),
        "goal": data.get("judging", {}).get("goal", "fewest_judges"),
        "allow_below_level": bool(data.get("judging", {}).get("allow_below_level", True)),
        "fixed": [dict(block) for block in data.get("fixed", [])],
        "display": dict(data.get("display", {})),
        "medals": dict(data.get("medals", {})),
        "preferred_minutes_per_competitor": flights.get("preferred_minutes_per_competitor", 2.5),
        "warmup_minutes": flights.get("warmup_minutes", 15),
    }


# What the form says about each day, written into its [[days]] block.
DAY_FORM_KEYS = ("break_start", "setup", "setup_minutes", "setdown", "setdown_minutes", "setdown_kind", "setdown_label",
                 "setdown_when", "has_break")


def settings_data_from_form(form, base=None):
    """
    The settings file's data with the form's values in place of its own.
    Anything not on the form keeps its value from config/competition.toml.
    """
    data = copy.deepcopy(read_settings_data() if base is None else base)
    # A day keeps what the settings file says about it that isn't on the
    # form, such as a fixed break time or the classes it must run.
    in_file = {str(d.get("name", "")).strip().casefold(): d for d in data.get("days") or []}
    timings = data.get("timings", {})
    usual_setup, usual_setdown = timings.get("setup_minutes", 30), timings.get("setdown_minutes", 15)
    days = []
    rows = [d for d in form["days"] if str(d.get("name") or "").strip()]  # Leave out empty rows.
    for number, day in enumerate(rows):
        name = str(day["name"]).strip()
        merged = {k: v for k, v in in_file.get(name.casefold(), {}).items() if k not in DAY_FORM_KEYS}
        merged.update({"name": name, "start": str(day.get("start") or "").strip(),
                       "end": str(day.get("end") or "").strip(), "has_break": bool(day.get("has_break", True))})
        # The form's fixed break time, if it has one; otherwise the file's.
        if day.get("break_start"):
            merged["break_start"] = str(day["break_start"]).strip()
        elif "break_start" in day:
            merged.pop("break_start", None)
        elif in_file.get(name.casefold(), {}).get("break_start"):
            merged["break_start"] = in_file[name.casefold()]["break_start"]
        if not merged["has_break"]:
            merged.pop("break_start", None)
        if "setup" in day:
            merged["setup"] = day["setup"]
            # A day's own time is only written when it isn't the usual one.
            if day["setup"] == SETUP_DURING and day.get("setup_minutes") not in (None, usual_setup):
                merged["setup_minutes"] = int(day["setup_minutes"])
        job = day.get("end_of_day")
        if job and number < len(rows) - 1:  # The last day always ends with set-down.
            merged.update({"setdown": True, "setdown_kind": job.get("kind", "full"),
                           "setdown_when": job.get("when", SETDOWN_DURING)})
            label = str(job.get("label") or "").strip()
            if label and label != SETDOWN_KINDS[merged["setdown_kind"]]:
                merged["setdown_label"] = label
            if merged["setdown_when"] == SETDOWN_DURING and job.get("minutes") not in (None, usual_setdown):
                merged["setdown_minutes"] = int(job["minutes"])
        days.append(merged)
    data["days"] = days
    competition = data.setdefault("competition", {})
    competition.pop("first_date", None)
    if form.get("first_date"):
        competition["first_date"] = str(form["first_date"])
    competition["days_not_consecutive"] = bool(form.get("days_not_consecutive", False))
    venue = data.setdefault("venue", {})
    venue["trampolines"] = int(form["trampolines"])
    venue["ultimates"] = sorted(int(n) for n in form["ultimates"] if int(n) <= int(form["trampolines"]))
    venue["dmt_panels"] = int(form["dmt_panels"])
    venue["tumbling_panels"] = int(form["tumbling_panels"])
    timings = data.setdefault("timings", {})
    for name in ("break_minutes", "setdown_minutes", "medal_ceremony_minutes"):
        timings[name] = int(form[name])
    if "elite_walkout_minutes" in form:
        timings["elite_walkout_minutes"] = int(form["elite_walkout_minutes"])
    data.setdefault("judging", {})["goal"] = form["goal"]
    if "allow_below_level" in form:
        data["judging"]["allow_below_level"] = bool(form["allow_below_level"])
    if "fixed" in form:
        data["fixed"] = [dict(block) for block in form["fixed"]]
        if not data["fixed"]:
            del data["fixed"]
    if "medals" in form:
        data["medals"] = {k: v for k, v in form["medals"].items() if v is not None}
    if "display" in form:
        data.pop("display", None)
        if form["display"].get("enabled"):
            data["display"] = {k: v for k, v in form["display"].items() if v is not None}
    flights = data.setdefault("flights", {})
    flights["preferred_minutes_per_competitor"] = float(form["preferred_minutes_per_competitor"])
    flights["warmup_minutes"] = int(form["warmup_minutes"])
    return data


def settings_from_form(form, base=None):
    """Checked settings from the form. Raises SettingsError with a message for the organiser."""
    return settings_from_data(settings_data_from_form(form, base))


@dataclass
class Outcome:
    """What a run gives the organiser."""

    files: dict                  # output name -> (file name, bytes)
    checks: list                 # (issue, detail): things to check
    match_issues: int            # rows in the match report
    days: list = field(default_factory=list)  # (day, finishing time, people judging)
    medals: dict = field(default_factory=dict)  # {"Gold": n, ..., "Total": n}
    ceremony: str | None = None
    # Each flight group as scheduled, for changing the timetable: dicts with
    # name, classes, day, panel, warm-up, start and end.
    schedule: list = field(default_factory=list)
    # The display's judges: (role, name, club, note), and when it's on.
    display: list = field(default_factory=list)
    display_time: str | None = None

    def zip_bytes(self):
        """Every output file in one zip."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for file_name, content in self.files.values():
                archive.writestr(file_name, content)
        return buffer.getvalue()


def run_uploads(competitors, judges, settings, preferences=None, judge_preferences=None, links=None):
    """
    Run the scheduler on uploaded files, each (file name, bytes), in a
    temporary folder. `preferences` is an uploaded preferences file, and
    `judge_preferences` preferences already read, such as from the app's
    table, which win. `links` changes who is who. Returns an Outcome.
    """
    with tempfile.TemporaryDirectory(prefix="trampoline_scheduler_") as folder:
        folder = Path(folder)
        competitors_name = "competitors" + Path(competitors[0]).suffix
        judges_name = "judges" + Path(judges[0]).suffix
        (folder / competitors_name).write_bytes(competitors[1])
        (folder / judges_name).write_bytes(judges[1])
        preferences_file = None
        if preferences is not None:
            preferences_file = folder / ("judge_preferences" + (Path(preferences[0]).suffix or ".csv"))
            preferences_file.write_bytes(preferences[1])
        output = folder / "created_files"
        # With no preferences file, run() looks for one in the folder and finds none.
        result = run(folder, output, competitors_name, judges_name, settings=settings,
                     preferences_file=preferences_file, preferences=judge_preferences, links=links)
        files = {name: (file_name, (output / file_name).read_bytes())
                 for name, file_name in OUTPUT_FILES.items() if (output / file_name).exists()}
    return _outcome(result, files)


def run_folder(data_dir, competitors_file, judges_file, settings, judge_preferences=None, links=None):
    """Run the scheduler on files already in a folder, such as the sample data, without changing it."""
    data_dir = Path(data_dir)
    return run_uploads((competitors_file, (data_dir / competitors_file).read_bytes()),
                       (judges_file, (data_dir / judges_file).read_bytes()), settings,
                       judge_preferences=judge_preferences, links=links)


# ---------------------------------------------------------------------------
# Reading the files as soon as they're added
# ---------------------------------------------------------------------------

def read_uploads(competitors, judges, settings):
    """The two uploaded exports, each (file name, bytes), read ready for build_people: (competitors, judges)."""
    with tempfile.TemporaryDirectory(prefix="trampoline_scheduler_") as folder:
        folder = Path(folder)
        names = []
        for prefix, (name, content) in (("competitors", competitors), ("judges", judges)):
            names.append(prefix + Path(name).suffix)
            (folder / names[-1]).write_bytes(content)
        return read_files(folder, *names, settings)


def read_sample(data_dir, competitors_file, judges_file, settings):
    """The sample exports, read the same way."""
    return read_files(data_dir, competitors_file, judges_file, settings)


def match_people(frames, settings, links=None):
    """(people, match report) from read files, with the organisers' links."""
    return build_people(frames[0], frames[1], settings, links)


NOT_COMPETING = "Not competing"


def competitor_choices(people):
    """{label: person key} for everyone competing, for choosing who a judge is."""
    return {f"{p.label} ({p.club}): {', '.join(e.class_name for e in p.entries)}": p.key
            for p in people.values() if p.is_competing}


def links_of(people):
    """{judge id: person key of the competitor they are, or None}."""
    return {p.judging.judge_id: (p.key if p.is_competing else None)
            for p in people.values() if p.judging is not None}


def to_check(people, report):
    """Judge IDs whose link the organisers should check: same names and clubs, and close spellings."""
    from .people import normalise

    same = {(normalise(n), normalise(c)) for n, c, _ in report.same_name_and_club}
    hinted = {normalise(detail.removeprefix("Possible match: ")) for _, _, detail in report.competitors_without_judging
              if detail.startswith("Possible match: ")}
    checks = set()
    for person in people.values():
        judging = person.judging
        if judging is None:
            continue
        base = (normalise(judging.file_name or person.name), normalise(judging.file_club or person.club))
        if base in same or (not person.is_competing and base[0] in hinted):
            checks.add(judging.judge_id)
    return checks


def links_table(people, report):
    """One row per judge, with who they are linked to, those to check first."""
    import pandas as pd

    from .people import judge_order

    choices = {key: label for label, key in competitor_choices(people).items()}
    checks = to_check(people, report)
    judges, ties = judge_order(people)
    checks |= {p.judging.judge_id for same in ties for p in same}
    rows = []
    for person in judges:
        judging = person.judging
        rows.append({"Please check": judging.judge_id in checks, "Judge ID": judging.judge_id,
                     "Judge file name": judging.file_name or person.name, "Club": judging.file_club or person.club,
                     "Can judge": can_judge_summary(judging),
                     "Same person as": choices.get(person.key) if person.is_competing else NOT_COMPETING})
    return pd.DataFrame(rows, columns=["Please check", "Judge ID", "Judge file name", "Club", "Can judge",
                                       "Same person as"])


def tie_warnings(people):
    """A sentence for each group of judges who are the same on name, club, competing level and judging."""
    from .people import judge_order

    _, ties = judge_order(people)
    return [f"{len(same)} judges can't be told apart: {same[0].judging.file_name or same[0].name} "
            f"({same[0].club}), judge IDs {', '.join(str(p.judging.judge_id) for p in same)}. They have the same "
            "name and club, compete at the same level and can judge the same. Check the TrampOnline files."
            for same in ties]


def links_from_table(frame, choices, automatic):
    """
    The organisers' links from the edited table: {judge id: person key or
    None}, only where they differ from `automatic` (links_of the people
    matched with no links).
    """
    links = {}
    for _, row in frame.iterrows():
        judge_id = int(row["Judge ID"])
        chosen = row["Same person as"]
        key = None if chosen in (None, NOT_COMPETING) or chosen != chosen else choices.get(chosen)
        if chosen not in (None, NOT_COMPETING) and chosen == chosen and key is None:
            continue  # A choice that no longer exists.
        if automatic.get(judge_id, None) != key:
            links[judge_id] = key
    return links


def preferences_from_table(frame):
    """Preferences from the app's P / X table, by judge ID."""
    return preferences_from_frame(frame)


def preferences_from_upload(name, content):
    """Preferences from an uploaded sheet, (file name, bytes)."""
    from .preferences import load_preferences

    with tempfile.TemporaryDirectory(prefix="trampoline_scheduler_") as folder:
        path = Path(folder) / ("preferences" + (Path(name).suffix or ".csv"))
        path.write_bytes(content)
        return load_preferences(path)


def preference_sheet_bytes(people, preferences):
    """The preferences sheet as Excel bytes, for downloading."""
    from .preferences import write_preference_sheet

    buffer = io.BytesIO()
    write_preference_sheet(buffer, people, preferences)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Judges available each day
# ---------------------------------------------------------------------------

@dataclass
class DayAvailability:
    day: str
    available: int     # Judges who said they can come that day.
    at_once: int       # People needed to judge every panel at once.

    @property
    def short(self):
        return self.available < self.at_once


def panels_at_once_need(settings):
    """People needed to judge every trampoline, DMT and tumbling panel at the same time."""
    from .settings import ALL_TRAMPOLINES, FREE_BOUNCING_FROM

    venue, panels = settings.venue, settings.judging.panels
    trampolines = venue.trampolines
    if isinstance(venue.trampolines_to_use, int):
        trampolines = venue.trampolines_to_use
    elif venue.trampolines_to_use == ALL_TRAMPOLINES and venue.free_bouncing and trampolines >= FREE_BOUNCING_FROM:
        trampolines -= 1  # One is kept for free bouncing.
    return (trampolines * sum(panels["TRI"].values()) + venue.dmt_panels * sum(panels["DMT"].values())
            + venue.tumbling_panels * sum(panels["TUM"].values()))


def availability_check(people, settings):
    """
    (days, notes): judges available each day against the people needed to
    run every panel at once, and judges to check: an unclear answer, or a
    day that isn't part of the competition.
    """
    from .settings import WEEKDAYS

    judges = [p for p in people.values() if p.judging is not None]
    need = panels_at_once_need(settings)
    days = [DayAvailability(day.name, sum(p.judging.available_on(day.name) for p in judges), need)
            for day in settings.days]
    names = {day.name.casefold() for day in settings.days}
    notes = []
    for person in judges:
        answer = person.judging.availability
        if not person.judging.availability_is_clear:
            notes.append(f"{person.label} ({person.club}): availability \"{answer or 'blank'}\" is unclear, so "
                         "they're counted as available every day")
            continue
        named = [d for d in WEEKDAYS if d.casefold() in answer.casefold()]
        if named and "all" not in answer.casefold() and not any(d.casefold() in names for d in named):
            notes.append(f"{person.label} ({person.club}): available \"{answer}\", which isn't a competition day")
    return days, notes


def judging_shortages(people, settings):
    """(class or merged flight, role, needed, qualified) for roles short of qualified judges."""
    from .flight_groups import build_flight_groups
    from .judging_report import build_judging_report
    from .settings import PANEL_ROLES

    report = build_judging_report(people, settings, build_flight_groups(people, settings))
    return [(c.needs.name, PANEL_ROLES[c.role], c.needed, len(c.qualified)) for c in report.shortages]


def _outcome(result, files):
    timetable, judging = result.timetable, result.judging
    days, ceremony, display_time = [], None, None
    for plan in timetable.days:
        if plan.flights:
            days.append((plan.day.name, clock(plan.last_end), len(judging.judges_on(plan.day.name))))
        for start, end, activity in day_wide_events(plan, timetable.settings):
            if activity == "Medal ceremony" and plan.flights:
                ceremony = f"{day_title(plan.day)} {clock(start)} - {clock(end)}"
            if activity == "Display":
                display_time = f"{day_title(plan.day)} {clock(start)} - {clock(end)}"
    return Outcome(files=files, checks=list(timetable.notes) + list(judging.notes),
                   match_issues=len(result.match_report.rows()), days=days,
                   medals=medal_totals(result.medals), ceremony=ceremony, schedule=scheduled_groups(timetable),
                   display=[(p.role, p.person.label if p.person else "", p.person.club if p.person else "", p.note)
                            for p in (result.display.places if result.display else [])],
                   display_time=display_time)


def scheduled_groups(timetable):
    """Each flight group on the timetable, in day and time order, for the page's Change the timetable."""
    rows = []
    for plan in timetable.days:
        by_group = {}
        for flight in plan.flights:
            by_group.setdefault(id(flight.group), []).append(flight)
        for flights in sorted(by_group.values(), key=lambda fs: min(f.start for f in fs)):
            first, last = min(flights, key=lambda f: f.number), max(flights, key=lambda f: f.end)
            rows.append({"name": first.group.name, "classes": [c.class_name for c in first.group.classes],
                         "day": plan.day.name, "panel": first.panel.name, "warmup": clock(first.warmup_start),
                         "start": clock(first.start), "end": clock(last.end)})
    return rows


def fix_block(class_name, day=None, start=None, not_before=None, not_after=None, time_is="competing",
              panel=None, after=None, after_how="later"):
    """A [[fixed]] block for the settings, leaving out what isn't set."""
    block = {"class": class_name}
    for key, value in (("day", day), ("start", start), ("not_before", not_before), ("not_after", not_after),
                       ("panel", panel), ("after", after)):
        if value:
            block[key] = value
    if time_is != "competing" and any(k in block for k in ("start", "not_before", "not_after")):
        block["time_is"] = time_is
    if after and after_how != "later":
        block["after_how"] = after_how
    return block


def describe_block(block):
    """A [[fixed]] block in words, for the page."""
    from .settings import FixedClass

    fix = FixedClass(block["class"], block.get("day"), block.get("start"), block.get("not_before"),
                     block.get("not_after"), block.get("time_is", "competing"), block.get("panel"),
                     block.get("after"), block.get("after_how", "later"))
    return f"**{fix.class_name}**: {fix.describe() or 'no change'}"
