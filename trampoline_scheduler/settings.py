"""
Competition settings that change from year to year, read from a TOML file.

The default file is config/competition.toml. Pass another file with
`python -m trampoline_scheduler --settings path/to/file.toml`.

Anything left out of the file uses the defaults below, which follow the rules
in docs/Scheduling_Rules.md.
"""

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .levels import TRI_LEVELS, parse_level_setting

DEFAULT_SETTINGS_FILE = Path(__file__).resolve().parent.parent / "config" / "competition.toml"

DISCIPLINES = ("TRI", "DMT", "TUM", "TRS")

# Panel roles as written in the settings file, in the order they are shown,
# with their display names. JudgeProfile uses the same names, except that
# "cjp" is its "chair", "dd" its "difficulty" and "desync" its "synchro".
PANEL_ROLES = {
    "cjp": "CJP",
    "dd": "DD",
    "execution": "Execution",
    "hd": "HD",
    "time_of_flight": "Time of Flight",
    "desync": "Desync",
    "marshal": "Marshal",
    "manual_scorekeeper": "Manual Scorekeeper",
    "digital_scorekeeper": "Digital Scorekeeper",
}

# The JudgeProfile role each panel role is checked against.
PROFILE_ROLES = {
    "cjp": "chair",
    "dd": "difficulty",
    "execution": "execution",
    "hd": "hd",
    "time_of_flight": "time_of_flight",
    "desync": "synchro",
    "marshal": "marshal",
    "manual_scorekeeper": "manual_scorekeeper",
    "digital_scorekeeper": "digital_scorekeeper",
}

_TRAMPOLINE_PANEL = {
    "cjp": 1, "dd": 1, "execution": 4, "hd": 2, "time_of_flight": 0, "desync": 0,
    "marshal": 1, "manual_scorekeeper": 1, "digital_scorekeeper": 1,
}
_DMT_TUM_PANEL = {**_TRAMPOLINE_PANEL, "hd": 0}

DEFAULT_PANELS = {
    "TRI": dict(_TRAMPOLINE_PANEL),
    "TRS": {**_TRAMPOLINE_PANEL, "dd": 2, "desync": 3},
    "DMT": dict(_DMT_TUM_PANEL),
    "TUM": dict(_DMT_TUM_PANEL),
}

# The fewest and most of a role a panel may have, where the rules set one.
# Anything not listed must be 0 or more.
ROLE_LIMITS = {
    "TRI": {"cjp": (1, 1), "dd": (1, 2), "execution": (1, 6), "desync": (0, 0)},
    "TRS": {"cjp": (1, 1), "dd": (2, 2), "execution": (1, 6), "desync": (2, 4)},
    "DMT": {"cjp": (1, 1), "dd": (1, 2), "execution": (1, 6), "hd": (0, 0),
            "time_of_flight": (0, 0), "desync": (0, 0)},
    "TUM": {"cjp": (1, 1), "dd": (1, 2), "execution": (1, 6), "hd": (0, 0),
            "time_of_flight": (0, 0), "desync": (0, 0)},
}

# Roles anyone can do. The organisers choose whether to use everyone in the
# judge file, or only those who signed up for the role.
OPEN_ROLES = ("time_of_flight", "marshal", "manual_scorekeeper", "digital_scorekeeper")
ANYONE = "anyone"
SIGNED_UP = "signed_up"
DEFAULT_OPEN_ROLES = {
    "time_of_flight": ANYONE,  # TrampOnline rarely has time of flight sign-ups.
    "marshal": SIGNED_UP,
    "manual_scorekeeper": SIGNED_UP,
    "digital_scorekeeper": SIGNED_UP,
}

FEWEST_JUDGES = "fewest_judges"
FINISH_EARLIEST = "finish_earliest"
GOALS = (FEWEST_JUDGES, FINISH_EARLIEST)


class SettingsError(ValueError):
    """A value in the settings file that can't be used."""


@dataclass(frozen=True)
class JudgingSettings:
    """Which judges each class needs, and how judges are chosen."""

    # Judge level needed for a class with no level of its own, such as Disability.
    unlevelled_class_level: int = TRI_LEVELS["Advanced"]

    # Judge level needed for particular classes, by exact ClassName. Overrides
    # the level worked out from the class name.
    class_levels: dict = field(default_factory=dict)

    # How many of each role a panel needs, by discipline.
    panels: dict = field(default_factory=lambda: {d: dict(p) for d, p in DEFAULT_PANELS.items()})

    # Changes to a discipline's panel for particular class levels:
    # {discipline: {level: {role: count}}}.
    level_panels: dict = field(default_factory=dict)

    # For each open role, ANYONE or SIGNED_UP.
    open_roles: dict = field(default_factory=lambda: dict(DEFAULT_OPEN_ROLES))

    # FEWEST_JUDGES or FINISH_EARLIEST.
    goal: str = FEWEST_JUDGES

    # Give every judge at least one panel off while panels are running.
    judge_breaks: bool = True
    # The shortest time off that counts as a judge's break.
    judge_break_minutes: int = 30
    # Judges assemble at their panel this long before its first flight competes.
    judge_assembly_minutes: int = 5

    def judge_level_needed(self, class_name, class_level):
        """The judge level a class needs, given the level parsed from its name (or None)."""
        override = self.class_levels.get(str(class_name).strip())
        if override is not None:
            return override
        return class_level if class_level is not None else self.unlevelled_class_level

    def panel_for(self, discipline, class_level):
        """How many of each role a class's panel needs: {role: count}."""
        panel = dict(self.panels[discipline])
        if class_level is not None:
            panel.update(self.level_panels.get(discipline, {}).get(class_level, {}))
        return panel


@dataclass(frozen=True)
class FlightSettings:
    """How classes are split into flights, and how long a flight takes."""

    # A class of up to this many competitors stays as one flight.
    single_flight_limit: int = 15
    # Larger classes are split into flights of at most this many competitors.
    max_flight_size: int = 12
    # Merge small flights (up to max_flight_size, at most two adjacent levels).
    merge_small_flights: bool = True
    # ClassNames, or whole disciplines ("TRS"), that are never merged.
    keep_separate: tuple = ()
    # The least competing time per competitor, covering both routines. The
    # scheduler gives more when there is time to spare.
    minutes_per_competitor: int = 2
    # The time per competitor the scheduler aims for. It only goes below this,
    # down to minutes_per_competitor, when nothing else fits.
    preferred_minutes_per_competitor: float = 2.5
    # Warm-up for each flight, straight before it competes.
    warmup_minutes: int = 15
    # Longest a flight may take, warm-up included.
    max_flight_minutes: int = 60


@dataclass(frozen=True)
class TimingSettings:
    """The parts of each day when nobody competes."""

    setup_minutes: int = 30
    general_warmup_minutes: int = 30
    break_minutes: int = 60
    after_break_warmup_minutes: int = 15
    # On a day with Elite or Elite-Pro and a break, every Elite and Elite-Pro
    # competitor walks out straight after the break. 0 for no walkout.
    elite_walkout_minutes: int = 5
    setdown_minutes: int = 15  # 15 to 30.
    # The medal ceremony, straight after set-down at the end of the last day.
    medal_ceremony_minutes: int = 30  # 30 to 60.
    # When the scheduler places the break, it starts between these times.
    break_earliest: str = "12:00"
    break_latest: str = "13:30"


@dataclass(frozen=True)
class DaySettings:
    """One day of the competition."""

    # A day name, matched against the judges' availability ("Saturday only").
    name: str = "Saturday"
    start: str = "09:00"
    end: str = "18:00"
    # False for a day with no break, such as a Friday evening.
    has_break: bool = True
    # Fixed break start, or None to let the scheduler place it.
    break_start: str | None = None
    # ClassNames that must run on this day.
    classes: tuple = ()
    # Whether the first day starts with set-up. False when it was done the day
    # before, so the day starts with the general warm-up. Later days don't use
    # it: they only have set-up when the day before ended with set-down.
    setup: bool = True
    # Whether the trampolines are set down at the end of this day, before the
    # next. Usually they aren't. The last day always ends with set-down.
    setdown: bool = False
    # How long that set-down takes, or None for [timings] setdown_minutes.
    # It can be a smaller job than the set-down at the end of the competition.
    setdown_minutes: int | None = None


@dataclass(frozen=True)
class VenueSettings:
    """The panels at the venue."""

    trampolines: int = 2
    # Trampoline numbers that are Ultimates. They take the highest levels.
    ultimates: tuple = (1,)
    dmt_panels: int = 0
    tumbling_panels: int = 0
    # "all" (every trampoline, keeping one free for free bouncing when there
    # are 4 or more), a number of trampolines, or "fewest" (as few as fit).
    trampolines_to_use: str | int = "all"
    # With "all" and 4 or more trampolines, keep one free for free bouncing
    # unless it's needed to fit the day.
    free_bouncing: bool = True


ALL_TRAMPOLINES = "all"
FEWEST_TRAMPOLINES = "fewest"
FREE_BOUNCING_FROM = 4  # Trampolines needed before one is kept for free bouncing.


@dataclass(frozen=True)
class Settings:
    judging: JudgingSettings = field(default_factory=JudgingSettings)
    flights: FlightSettings = field(default_factory=FlightSettings)
    timings: TimingSettings = field(default_factory=TimingSettings)
    days: tuple = (DaySettings(),)
    venue: VenueSettings = field(default_factory=VenueSettings)

    @property
    def day_names(self):
        return [day.name for day in self.days]


def load_settings(path=None):
    """
    Read settings from a TOML file.

    With no path, config/competition.toml is used if it exists, otherwise
    the defaults. Levels can be written as names ("Advanced") or numbers (4).
    Raises SettingsError for a value that can't be used.
    """
    if path is None:
        if not DEFAULT_SETTINGS_FILE.exists():
            return Settings()
        path = DEFAULT_SETTINGS_FILE

    with open(path, "rb") as file:
        data = tomllib.load(file)
    return settings_from_data(data)


def read_settings_data(path=None):
    """The settings file as a dict, before checking: config/competition.toml unless `path` is given."""
    path = path or DEFAULT_SETTINGS_FILE
    if not Path(path).exists():
        return {}
    with open(path, "rb") as file:
        return tomllib.load(file)


def settings_from_data(data):
    """
    Settings from a dict laid out like the settings file, such as one the
    app builds from its form. Raises SettingsError for a value that can't be
    used, just as load_settings does.
    """
    settings = Settings(
        judging=_judging(data.get("judging", {})),
        flights=_flights(data.get("flights", {})),
        timings=_timings(data.get("timings", {})),
        days=_days(data.get("days")),
        venue=_venue(data.get("venue", {})),
    )
    _check_days_fit(settings)
    return settings


def _judging(data):
    defaults = JudgingSettings()

    panels = {d: dict(p) for d, p in defaults.panels.items()}
    level_panels = {}
    for discipline, panel_data in data.get("panels", {}).items():
        if discipline not in DISCIPLINES:
            raise SettingsError(f"Unknown discipline [judging.panels.{discipline}]. Use one of: "
                                f"{', '.join(DISCIPLINES)}")
        panel_data = dict(panel_data)
        levels = panel_data.pop("levels", {})
        panels[discipline].update(_role_counts(panel_data, f"judging.panels.{discipline}"))
        level_panels[discipline] = {
            _panel_level(discipline, level): _role_counts(counts, f"judging.panels.{discipline}.levels.{level}")
            for level, counts in levels.items()
        }

    for discipline, panel in panels.items():
        _check_panel(discipline, panel, f"judging.panels.{discipline}")
        for level, changes in level_panels.get(discipline, {}).items():
            _check_panel(discipline, {**panel, **changes}, f"judging.panels.{discipline}.levels.{level}")

    open_roles = dict(defaults.open_roles)
    for role, value in data.get("open_roles", {}).items():
        if role not in OPEN_ROLES:
            raise SettingsError(f"[judging.open_roles] {role}: only {', '.join(OPEN_ROLES)} can be open")
        if value not in (ANYONE, SIGNED_UP):
            raise SettingsError(f"[judging.open_roles] {role} must be \"{ANYONE}\" or \"{SIGNED_UP}\", not {value!r}")
        open_roles[role] = value

    goal = data.get("goal", defaults.goal)
    if goal not in GOALS:
        raise SettingsError(f"[judging] goal must be one of {', '.join(GOALS)}, not {goal!r}")

    return JudgingSettings(
        unlevelled_class_level=parse_level_setting(
            data.get("unlevelled_class_level", defaults.unlevelled_class_level)),
        class_levels={
            name.strip(): parse_level_setting(level)
            for name, level in data.get("class_levels", {}).items()
        },
        panels=panels,
        level_panels=level_panels,
        open_roles=open_roles,
        goal=goal,
        judge_breaks=_bool(data.get("judge_breaks", defaults.judge_breaks), "judging.judge_breaks"),
        judge_break_minutes=_judge_break_minutes(data.get("judge_break_minutes", defaults.judge_break_minutes)),
        judge_assembly_minutes=_assembly_minutes(data.get("judge_assembly_minutes",
                                                          defaults.judge_assembly_minutes)),
    )


def _assembly_minutes(value):
    minutes = _whole_number(value, "judging.judge_assembly_minutes")
    _five_minutes(minutes, "judging.judge_assembly_minutes")
    return minutes


def _judge_break_minutes(value):
    minutes = _whole_number(value, "judging.judge_break_minutes", minimum=5)
    _five_minutes(minutes, "judging.judge_break_minutes")
    return minutes


def _role_counts(data, where):
    counts = {}
    for role, count in data.items():
        if role not in PANEL_ROLES:
            raise SettingsError(f"[{where}] unknown role {role!r}. Use: {', '.join(PANEL_ROLES)}")
        counts[role] = _whole_number(count, f"{where}.{role}")
    return counts


def _panel_level(discipline, level):
    """A level key under [judging.panels.X.levels]: "Elite", 5, or "Level 3"."""
    match = re.fullmatch(r"\s*Level\s+(\d+)\s*", str(level))
    if match:
        return int(match.group(1))
    if str(level).strip().isdigit():
        return int(level)
    try:
        return parse_level_setting(level)
    except ValueError as error:
        raise SettingsError(f"[judging.panels.{discipline}.levels] {error}") from None


def _check_panel(discipline, panel, where):
    for role, (low, high) in ROLE_LIMITS[discipline].items():
        count = panel.get(role, 0)
        if not low <= count <= high:
            allowed = str(low) if low == high else f"from {low} to {high}"
            raise SettingsError(f"[{where}] {role} must be {allowed} for {discipline}, not {count}")


def _flights(data):
    defaults = FlightSettings()
    values = {
        name: _whole_number(data.get(name, getattr(defaults, name)), f"flights.{name}", minimum=1)
        for name in ("single_flight_limit", "max_flight_size", "minutes_per_competitor",
                     "warmup_minutes", "max_flight_minutes")
    }
    for name in ("warmup_minutes", "max_flight_minutes"):
        _five_minutes(values[name], f"flights.{name}")
    if values["single_flight_limit"] < values["max_flight_size"]:
        raise SettingsError("[flights] single_flight_limit can't be smaller than max_flight_size")
    merge = _bool(data.get("merge_small_flights", defaults.merge_small_flights), "flights.merge_small_flights")
    keep_separate = data.get("keep_separate", [])
    if not isinstance(keep_separate, list) or not all(isinstance(n, str) for n in keep_separate):
        raise SettingsError('[flights] keep_separate must be a list of ClassNames or disciplines, '
                            'such as ["Synchro Level 1", "DMT"]')
    preferred = data.get("preferred_minutes_per_competitor", defaults.preferred_minutes_per_competitor)
    if (isinstance(preferred, bool) or not isinstance(preferred, (int, float))
            or preferred < values["minutes_per_competitor"]):
        raise SettingsError("[flights] preferred_minutes_per_competitor must be a number no smaller than "
                            f"minutes_per_competitor ({values['minutes_per_competitor']}), not {preferred!r}")
    return FlightSettings(merge_small_flights=merge, keep_separate=tuple(n.strip() for n in keep_separate),
                          preferred_minutes_per_competitor=float(preferred), **values)


# Lengths that must stay within agreed limits, in minutes.
TIMING_RANGES = {"setdown_minutes": (15, 30), "medal_ceremony_minutes": (30, 60)}
# A set-down between days can be a smaller job (agreed 10 December 2026).
BETWEEN_DAYS_SETDOWN = (5, 30)


def _timings(data):
    defaults = TimingSettings()
    values = {}
    for name in ("setup_minutes", "general_warmup_minutes", "break_minutes",
                 "after_break_warmup_minutes", "elite_walkout_minutes", "setdown_minutes",
                 "medal_ceremony_minutes"):
        values[name] = _whole_number(data.get(name, getattr(defaults, name)), f"timings.{name}")
        _five_minutes(values[name], f"timings.{name}")
    for name, (low, high) in TIMING_RANGES.items():
        if not low <= values[name] <= high:
            raise SettingsError(f"[timings] {name} must be between {low} and {high} minutes, not {values[name]}")
    for name in ("break_earliest", "break_latest"):
        values[name] = _clock(data.get(name, getattr(defaults, name)), f"timings.{name}")
    if minutes_of(values["break_earliest"]) > minutes_of(values["break_latest"]):
        raise SettingsError("[timings] break_earliest must be before break_latest")
    return TimingSettings(**values)


def _days(data):
    if data is None:
        return (DaySettings(),)
    if not data:
        raise SettingsError("[[days]] needs at least one day")
    days = []
    for number, day in enumerate(data, start=1):
        where = f"days ({number})"
        if "name" not in day:
            raise SettingsError(f"[[days]] day {number} needs a name, such as \"Saturday\"")
        start = _clock(day.get("start", DaySettings.start), f"{where}.start")
        end = _clock(day.get("end", DaySettings.end), f"{where}.end")
        if minutes_of(start) >= minutes_of(end):
            raise SettingsError(f"[[days]] {day['name']}: start must be before end")
        has_break = _bool(day.get("has_break", True), f"{where}.has_break")
        break_start = day.get("break_start")
        if not has_break and break_start not in (None, ""):
            raise SettingsError(f"[[days]] {day['name']}: has_break is false, so leave out break_start")
        setdown, setdown_minutes = _between_days_setdown(day, where, last=number == len(data))
        days.append(DaySettings(
            name=str(day["name"]).strip(),
            start=start,
            end=end,
            has_break=has_break,
            break_start=None if break_start in (None, "") else _clock(break_start, f"{where}.break_start"),
            classes=tuple(str(c).strip() for c in day.get("classes", [])),
            setdown=setdown,
            setdown_minutes=setdown_minutes,
            setup=_first_day_setup(day, where, first=number == 1),
        ))
    names = [day.name.casefold() for day in days]
    if len(set(names)) != len(names):
        raise SettingsError("[[days]] each day needs a different name")
    return tuple(days)


def _between_days_setdown(day, where, last):
    """(setdown, setdown_minutes) for a day: whether the trampolines are set down before the next day."""
    if last:
        if "setdown" in day or "setdown_minutes" in day:
            raise SettingsError(f"[[days]] {day['name']}: the last day always ends with set-down, so leave out "
                                "setdown here. Its length is [timings] setdown_minutes")
        return False, None
    setdown = _bool(day.get("setdown", False), f"{where}.setdown")
    minutes = day.get("setdown_minutes")
    if minutes is None:
        return setdown, None
    if not setdown:
        raise SettingsError(f"[[days]] {day['name']}: setdown_minutes is only used with setdown = true")
    minutes = _whole_number(minutes, f"{where}.setdown_minutes")
    _five_minutes(minutes, f"{where}.setdown_minutes")
    low, high = BETWEEN_DAYS_SETDOWN
    if not low <= minutes <= high:
        raise SettingsError(f"[[days]] {day['name']}: setdown_minutes must be between {low} and {high}, "
                            f"not {minutes}")
    return setdown, minutes


def _first_day_setup(day, where, first):
    """Whether a day's `setup` setting says it starts with set-up. Only the first day has the setting."""
    if not first:
        if "setup" in day:
            raise SettingsError(f"[[days]] {day['name']}: leave out setup here. A day after the first only has "
                                "set-up when the day before ends with set-down (setdown = true on that day)")
        return True
    return _bool(day.get("setup", True), f"{where}.setup")


def needs_setup(day, previous=None):
    """
    Whether `day` starts with set-up. The first day does unless it was done
    the day before. A later day only does if the trampolines were set down at
    the end of the day before, `previous`.
    """
    return day.setup if previous is None else previous.setdown


def setup_minutes(timings, day, previous=None):
    """How long set-up takes at the start of `day`, after `previous` (None for the first day)."""
    return timings.setup_minutes if needs_setup(day, previous) else 0


def previous_day(day, days):
    """The day before `day` in `days`, or None for the first day."""
    index = list(days).index(day)
    return days[index - 1] if index else None


def setdown_minutes(timings, day, last_day=False):
    """
    How long set-down takes at the end of `day`. The last day always ends with
    set-down. Other days only do if the organisers say so, which is unusual.
    """
    if last_day:
        return timings.setdown_minutes
    if not day.setdown:
        return 0
    return timings.setdown_minutes if day.setdown_minutes is None else day.setdown_minutes


def _venue(data):
    defaults = VenueSettings()
    trampolines = _whole_number(data.get("trampolines", defaults.trampolines), "venue.trampolines")
    ultimates = tuple(_whole_number(n, "venue.ultimates", minimum=1)
                      for n in data.get("ultimates", defaults.ultimates))
    if any(n > trampolines for n in ultimates):
        raise SettingsError(f"[venue] ultimates must be trampoline numbers from 1 to {trampolines}")
    to_use = data.get("trampolines_to_use", defaults.trampolines_to_use)
    if to_use not in (ALL_TRAMPOLINES, FEWEST_TRAMPOLINES) and not (
            isinstance(to_use, int) and not isinstance(to_use, bool) and 1 <= to_use <= trampolines):
        raise SettingsError(f'[venue] trampolines_to_use must be "{ALL_TRAMPOLINES}", "{FEWEST_TRAMPOLINES}" '
                            f"or a number from 1 to {trampolines}, not {to_use!r}")
    return VenueSettings(
        trampolines=trampolines,
        ultimates=tuple(sorted(set(ultimates))),
        trampolines_to_use=to_use,
        free_bouncing=_bool(data.get("free_bouncing", defaults.free_bouncing), "venue.free_bouncing"),
        dmt_panels=_whole_number(data.get("dmt_panels", defaults.dmt_panels), "venue.dmt_panels"),
        tumbling_panels=_whole_number(data.get("tumbling_panels", defaults.tumbling_panels),
                                      "venue.tumbling_panels"),
    )


def _check_days_fit(settings):
    """Each day must have room for set-up, warm-up, the break, set-down and, on the last day, the medals."""
    for day in settings.days:
        length = minutes_of(day.end) - minutes_of(day.start)
        last = day == settings.days[-1]
        fixed = non_competing_minutes(settings.timings, day, last_day=last,
                                      previous=previous_day(day, settings.days))
        if length <= fixed:
            ceremony = ", set-down and the medal ceremony" if last else (", set-down" if day.setdown else "")
            raise SettingsError(
                f"{day.name} is {length} minutes long, but set-up, warm-ups, the break{ceremony} "
                f"take {fixed} minutes, which leaves no time to compete")


def non_competing_minutes(timings, day, last_day=False, previous=None):
    """
    Minutes of a day with no competing: set-up (if any), warm-ups, the break (if any),
    set-down (if any) and, on the last day of the competition, the medal
    ceremony. `previous` is the day before, which decides a later day's set-up.
    """
    minutes = (setup_minutes(timings, day, previous) + timings.general_warmup_minutes
               + setdown_minutes(timings, day, last_day))
    if last_day:
        minutes += timings.medal_ceremony_minutes
    if day.has_break:
        minutes += timings.break_minutes + timings.after_break_warmup_minutes
    return minutes


def minutes_of(clock):
    """Minutes after midnight for an "HH:MM" time."""
    hours, minutes = clock.split(":")
    return int(hours) * 60 + int(minutes)


def _clock(value, where):
    """An "HH:MM" time on a 5-minute mark."""
    text = str(value).strip()
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", text)
    if not match or int(match.group(1)) > 23 or int(match.group(2)) > 59:
        raise SettingsError(f"[{where}] must be a time such as \"09:30\", not {value!r}")
    clock = f"{int(match.group(1)):02d}:{match.group(2)}"
    if minutes_of(clock) % 5:
        raise SettingsError(f"[{where}] must be on a 5-minute mark, such as 09:30 or 09:35, not {value!r}")
    return clock


def _whole_number(value, where, minimum=0):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise SettingsError(f"[{where}] must be a whole number of at least {minimum}, not {value!r}")
    return value


def _five_minutes(value, where):
    if value % 5:
        raise SettingsError(f"[{where}] must be a multiple of 5 minutes, not {value}")


def _bool(value, where):
    if not isinstance(value, bool):
        raise SettingsError(f"[{where}] must be true or false, not {value!r}")
    return value
