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
from .pipeline import OUTPUT_FILES, run
from .settings import read_settings_data, settings_from_data
from .timetable import clock, day_wide_events

# The files offered on their own, in this order. Everything is in the zip.
MAIN_DOWNLOADS = ("competition_workbook", "judging_report", "match_report")
DOWNLOAD_LABELS = {
    "competition_workbook": "Competition workbook",
    "judging_report": "Judging report",
    "match_report": "Match report",
}


def form_defaults(data=None):
    """
    The form's starting values, from config/competition.toml (or `data`),
    falling back to the defaults the scheduler uses.
    """
    data = read_settings_data() if data is None else data
    timings, venue, flights = data.get("timings", {}), data.get("venue", {}), data.get("flights", {})
    days = data.get("days") or [{"name": "Saturday", "start": "09:00", "end": "18:00"}]
    return {
        "days": [{"name": d.get("name", ""), "start": d.get("start", "09:00"), "end": d.get("end", "18:00"),
                  "has_break": d.get("has_break", True)} for d in days],
        "trampolines": venue.get("trampolines", 3),
        "ultimates": list(venue.get("ultimates", [1])),
        "dmt_panels": venue.get("dmt_panels", 1),
        "tumbling_panels": venue.get("tumbling_panels", 1),
        "break_minutes": timings.get("break_minutes", 60),
        "setdown_minutes": timings.get("setdown_minutes", 15),
        "medal_ceremony_minutes": timings.get("medal_ceremony_minutes", 30),
        # Whether the first day starts with set-up. It may have been done the day before.
        "first_day_setup": bool(days[0].get("setup", True)),
        # Days whose trampolines are set down before the next, with how long it takes.
        "between_days": {d["name"]: d.get("setdown_minutes", timings.get("setdown_minutes", 15))
                         for d in days[:-1] if d.get("setdown")},
        "goal": data.get("judging", {}).get("goal", "fewest_judges"),
        "preferred_minutes_per_competitor": flights.get("preferred_minutes_per_competitor", 2.5),
        "warmup_minutes": flights.get("warmup_minutes", 15),
    }


def settings_data_from_form(form, base=None):
    """
    The settings file's data with the form's values in place of its own.
    Anything not on the form keeps its value from config/competition.toml.
    """
    data = copy.deepcopy(read_settings_data() if base is None else base)
    # A day keeps what the settings file says about it that isn't on the
    # form, such as a fixed break time or the classes it must run.
    in_file = {str(d.get("name", "")).strip().casefold(): d for d in data.get("days") or []}
    days = []
    for day in form["days"]:
        name = str(day.get("name") or "").strip()
        if not name:
            continue  # An empty row in the days table.
        merged = {k: v for k, v in in_file.get(name.casefold(), {}).items() if k not in ("setdown", "setdown_minutes")}
        merged.update({"name": name, "start": str(day.get("start") or "").strip(),
                       "end": str(day.get("end") or "").strip(), "has_break": bool(day.get("has_break", True))})
        if not merged["has_break"]:
            merged.pop("break_start", None)
        days.append(merged)
    if days:
        days[0]["setup"] = bool(form.get("first_day_setup", True))
    between = form.get("between_days", {})
    for day in days[:-1]:  # The last day always ends with set-down.
        if day["name"] in between:
            day["setdown"] = True
            day["setdown_minutes"] = int(between[day["name"]])
    data["days"] = days
    venue = data.setdefault("venue", {})
    venue["trampolines"] = int(form["trampolines"])
    venue["ultimates"] = sorted(int(n) for n in form["ultimates"] if int(n) <= int(form["trampolines"]))
    venue["dmt_panels"] = int(form["dmt_panels"])
    venue["tumbling_panels"] = int(form["tumbling_panels"])
    timings = data.setdefault("timings", {})
    for name in ("break_minutes", "setdown_minutes", "medal_ceremony_minutes"):
        timings[name] = int(form[name])
    data.setdefault("judging", {})["goal"] = form["goal"]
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

    def zip_bytes(self):
        """Every output file in one zip."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for file_name, content in self.files.values():
                archive.writestr(file_name, content)
        return buffer.getvalue()


def run_uploads(competitors, judges, settings, preferences=None):
    """
    Run the scheduler on uploaded files, each (file name, bytes), in a
    temporary folder. Returns an Outcome.
    """
    with tempfile.TemporaryDirectory(prefix="trampoline_scheduler_") as folder:
        folder = Path(folder)
        competitors_name = "competitors" + Path(competitors[0]).suffix
        judges_name = "judges" + Path(judges[0]).suffix
        (folder / competitors_name).write_bytes(competitors[1])
        (folder / judges_name).write_bytes(judges[1])
        preferences_file = None
        if preferences is not None:
            preferences_file = folder / "judge_preferences.csv"
            preferences_file.write_bytes(preferences[1])
        output = folder / "created_files"
        # With no preferences file, run() looks for one in the folder and finds none.
        result = run(folder, output, competitors_name, judges_name, settings=settings,
                     preferences_file=preferences_file)
        files = {name: (file_name, (output / file_name).read_bytes())
                 for name, file_name in OUTPUT_FILES.items() if (output / file_name).exists()}
    return _outcome(result, files)


def run_folder(data_dir, competitors_file, judges_file, settings):
    """Run the scheduler on files already in a folder, such as the sample data, without changing it."""
    data_dir = Path(data_dir)
    return run_uploads((competitors_file, (data_dir / competitors_file).read_bytes()),
                       (judges_file, (data_dir / judges_file).read_bytes()), settings)


def _outcome(result, files):
    timetable, judging = result.timetable, result.judging
    days, ceremony = [], None
    for plan in timetable.days:
        if plan.flights:
            days.append((plan.day.name, clock(plan.last_end), len(judging.judges_on(plan.day.name))))
        for start, end, activity in day_wide_events(plan, timetable.settings):
            if activity == "Medal ceremony" and plan.flights:
                ceremony = f"{plan.day.name} {clock(start)} - {clock(end)}"
    return Outcome(files=files, checks=list(timetable.notes) + list(judging.notes),
                   match_issues=len(result.match_report.rows()), days=days,
                   medals=medal_totals(result.medals), ceremony=ceremony)
