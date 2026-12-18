"""
Competition settings that change from year to year, read from a TOML file.

The default file is config/competition.toml. Pass another file with
`python -m trampoline_scheduler --settings path/to/file.toml`.

Anything left out of the file uses the defaults below, which follow the rules
in docs/Scheduling_Rules.md.
"""

import re
import tomllib
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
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
    # Whether a CJP, DD or Execution place may go, as a last resort, to a
    # judge below the level the class needs (agreed 18 December 2026). With
    # false, such a place is left empty, and a summary compares the two.
    allow_below_level: bool = True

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
    setdown_minutes: int = 15  # 5 to 180.
    # The medal ceremony, straight after set-down at the end of the last day.
    medal_ceremony_minutes: int = 30  # 30 to 60.
    # When the scheduler places the break, it starts between these times.
    break_earliest: str = "12:00"
    break_latest: str = "13:30"


SETUP_DURING, SETUP_BEFORE, SETUP_NONE = "during", "before", "none"
SETUP_CHOICES = (SETUP_DURING, SETUP_BEFORE, SETUP_NONE)
SETDOWN_DURING, SETDOWN_AFTER = "during", "after"
# Kinds of job at the end of a day, with their usual wording.
SETDOWN_KINDS = {"full": "Set-down", "partial": "Partial set-down", "move": "Move trampolines"}
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


@dataclass(frozen=True)
class DaySettings:
    """One day of the competition."""

    # A day name, matched against the judges' availability ("Saturday only").
    name: str = "Saturday"
    start: str = "09:00"
    end: str = "17:00"
    # False for a day with no break, such as a Friday evening.
    has_break: bool = True
    # Fixed break start, or None to let the scheduler place it.
    break_start: str | None = None
    # ClassNames that must run on this day.
    classes: tuple = ()
    # Set-up at the start of the day: "during" (on the timetable), "before"
    # (done before the day, such as the evening before, so it is only a note)
    # or "none" (the trampolines are already up). The first day defaults to
    # "during". A later day defaults to "during" after a day with an
    # end-of-day job and "none" otherwise, but the organisers decide. None
    # works it out from the day before; true and false are read as in
    # setup_choice.
    setup: str | bool | None = None
    # How long that set-up takes, or None for [timings] setup_minutes.
    setup_minutes: int | None = None
    # Whether there is a job at the end of this day, before the next: a full
    # set-down, a partial set-down or moving the trampolines. Usually there
    # isn't. The last day always ends with a full set-down.
    setdown: bool = False
    # How long that job takes, or None for [timings] setdown_minutes.
    # It can be a smaller job than the set-down at the end of the competition.
    setdown_minutes: int | None = None
    # "full", "partial" or "move".
    setdown_kind: str = "full"
    # The organisers' wording for the job, or None for the usual wording.
    setdown_label: str | None = None
    # "during" (on the timetable, straight after the last flight) or "after"
    # (once the competition day is over, so it is only a note).
    setdown_when: str = SETDOWN_DURING
    # The date, "YYYY-MM-DD", when [competition] first_date is given.
    date: str | None = None

    @property
    def setdown_activity(self):
        """The end-of-day job's name on the timetable, in the organisers' wording."""
        return self.setdown_label or SETDOWN_KINDS[self.setdown_kind]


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


TIME_IS_COMPETING, TIME_IS_WARMUP = "competing", "warmup"
AFTER_NEXT, AFTER_LATER = "next", "later"
PANEL_KINDS = ("Trampoline", "DMT", "Tumbling")


@dataclass(frozen=True)
class FixedClass:
    """
    The organisers' fix for one class, after seeing a timetable (agreed 18
    December 2026). A merged flight with the class in it is fixed the same
    way. Each part is optional.

    - day: the day it runs.
    - start: the exact time it starts, or not_before and not_after: the
      earliest and latest. `time_is` says whether these are when it starts
      competing (default) or warming up.
    - panel: the panel it runs on, such as "Trampoline 2".
    - after: a class it follows. `after_how` is "next" (straight after it on
      the same panel) or "later" (any panel, once it has finished
      competing).

    When a time can't be kept, the class goes at the nearest time that works
    and it is flagged.
    """

    class_name: str
    day: str | None = None
    start: str | None = None
    not_before: str | None = None
    not_after: str | None = None
    time_is: str = TIME_IS_COMPETING
    panel: str | None = None
    after: str | None = None
    after_how: str = AFTER_LATER

    @property
    def window(self):
        """(earliest, latest) start in minutes, either or both None."""
        if self.start is not None:
            return minutes_of(self.start), minutes_of(self.start)
        return (None if self.not_before is None else minutes_of(self.not_before),
                None if self.not_after is None else minutes_of(self.not_after))

    def describe(self):
        """The fix in words: "starts competing at 10:30 on Trampoline 2"."""
        what = "starts competing" if self.time_is == TIME_IS_COMPETING else "starts warming up"
        parts = []
        if self.day:
            parts.append(f"on {self.day}")
        if self.start:
            parts.append(f"{what} at {self.start}")
        else:
            if self.not_before:
                parts.append(f"{what} no sooner than {self.not_before}")
            if self.not_after:
                parts.append(f"{what} no later than {self.not_after}")
        if self.panel:
            parts.append(f"on {self.panel}")
        if self.after:
            parts.append(f"straight after {self.after} on the same panel" if self.after_how == AFTER_NEXT
                         else f"once {self.after} has finished")
        return ", ".join(parts)


# What else can happen during the display's set-up, warm-up and set-down.
FLOOR_CLOSED, FLOOR_FREE_BOUNCING, FLOOR_COMPETING = "closed", "free_bouncing", "competing"
FLOOR_CHOICES = (FLOOR_CLOSED, FLOOR_FREE_BOUNCING, FLOOR_COMPETING)
DISPLAY_RANDOM, DISPLAY_BLANK = "random", "blank"
HEAD_JUDGE_AUTO = "auto"
# Limits agreed 18 December 2026.
DISPLAY_JOB_MINUTES = (0, 60)       # Display set-up and set-down.
DISPLAY_MINUTES_PER_CLUB = (5, 15)  # A club's display.
DISPLAY_WARMUP_PER_CLUB = (1, 15)   # A club's display warm-up.
DISPLAY_WARMUP_MINUTES = (0, 60)
DISPLAY_MINUTES = (5, 240)


@dataclass(frozen=True)
class DisplayPhase:
    """The display's set-up, warm-up or set-down: how long, and what else can happen meanwhile."""

    minutes: int = 0
    # "closed" (nothing else), "free_bouncing" (on `trampolines` only) or
    # "competing" (flights carry on).
    floor: str = FLOOR_CLOSED
    trampolines: tuple = ()


@dataclass(frozen=True)
class DisplaySettings:
    """
    The display: clubs perform a routine and are marked on how nice and
    inventive it is (agreed 18 December 2026). Each club has at most one
    entry. Nothing competes while the display is on: it takes the whole floor.
    """

    enabled: bool = False
    clubs: tuple = ()
    # The day it's on, or None for the last day.
    day: str | None = None
    # When the display itself starts, or None for the end of the day, just
    # before set-down.
    start: str | None = None
    # A fixed length, or a length per club (5 to 15 minutes).
    minutes: int | None = None
    minutes_per_club: int | None = None
    warmup_minutes: int = 0
    warmup_minutes_per_club: int | None = None
    setup: DisplayPhase = field(default_factory=DisplayPhase)
    warmup_floor: str = FLOOR_CLOSED
    warmup_trampolines: tuple = ()
    setdown: DisplayPhase = field(default_factory=DisplayPhase)
    # Judges: how many, picked at random or left blank, and the head judge:
    # a name from the judge file, or "auto" for the most experienced.
    judges: int = 3
    judge_choice: str = DISPLAY_RANDOM
    head_judge: str = HEAD_JUDGE_AUTO
    # Changes the random choice, to pick again.
    judge_seed: int = 0

    @property
    def length(self):
        """The display's minutes, on a 5-minute mark."""
        if self.minutes_per_club is not None:
            return ceil_to_5(self.minutes_per_club * len(self.clubs))
        return self.minutes or 0

    @property
    def warmup(self):
        """The display warm-up's minutes, on a 5-minute mark."""
        if self.warmup_minutes_per_club is not None:
            return ceil_to_5(self.warmup_minutes_per_club * len(self.clubs))
        return self.warmup_minutes

    @property
    def warmup_phase(self):
        return DisplayPhase(self.warmup, self.warmup_floor, self.warmup_trampolines)

    @property
    def total(self):
        return self.setup.minutes + self.warmup + self.length + self.setdown.minutes


def ceil_to_5(minutes):
    return -(-int(minutes) // 5) * 5


OPEN, CLOSED, BOTH = "open", "closed", "both"


@dataclass(frozen=True)
class MedalSettings:
    """
    How medals are awarded (agreed 18 December 2026).

    - guests_get_medals: whether guests count and take medals. Default no.
    - competition: "open" (every club can medal) or "closed", where only
      `closed_clubs` belong to the closed category.
    - ceremonies, for a closed competition: "open" (one ceremony per class,
      every club), "closed" (one ceremony per class, only the closed clubs)
      or "both" (two ceremonies per class, one each).
    - medals_for, with both: which ceremonies get medals, "both", "open" or
      "closed". The other may give something else instead.
    """

    guests_get_medals: bool = False
    competition: str = OPEN
    closed_clubs: tuple = ()
    ceremonies: str = OPEN
    medals_for: str = BOTH

    @property
    def open_medals(self):
        """Whether the open results get medals."""
        if self.competition == OPEN or self.ceremonies == OPEN:
            return True
        return self.ceremonies == BOTH and self.medals_for in (BOTH, OPEN)

    @property
    def closed_medals(self):
        """Whether the closed results get medals."""
        if self.competition == OPEN:
            return False
        return self.ceremonies == CLOSED or (self.ceremonies == BOTH and self.medals_for in (BOTH, CLOSED))


@dataclass(frozen=True)
class Settings:
    judging: JudgingSettings = field(default_factory=JudgingSettings)
    flights: FlightSettings = field(default_factory=FlightSettings)
    timings: TimingSettings = field(default_factory=TimingSettings)
    days: tuple = (DaySettings(),)
    venue: VenueSettings = field(default_factory=VenueSettings)
    # The organisers' fixes for particular classes.
    fixed: tuple = ()
    display: DisplaySettings = field(default_factory=DisplaySettings)
    medals: MedalSettings = field(default_factory=MedalSettings)

    @property
    def display_day(self):
        """The DaySettings the display is on, or None with no display."""
        if not self.display.enabled:
            return None
        if self.display.day is None:
            return self.days[-1]
        return next(day for day in self.days if day.name == self.display.day)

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
        days=_days(data.get("days"), data.get("competition", {})),
        venue=_venue(data.get("venue", {})),
    )
    settings = replace(settings, fixed=_fixed(data.get("fixed", []), settings),
                       display=_display(data.get("display", {}), settings),
                       medals=_medals(data.get("medals", {})))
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
        allow_below_level=_bool(data.get("allow_below_level", defaults.allow_below_level),
                                "judging.allow_below_level"),
    )


def _medals(data):
    """The [medals] table, checked."""
    def choice(name, options, default):
        value = data.get(name, default)
        if value not in options:
            raise SettingsError(f"[medals] {name} must be one of {', '.join(options)}, not {value!r}")
        return value

    competition = choice("competition", (OPEN, CLOSED), OPEN)
    clubs = data.get("closed_clubs", [])
    if not isinstance(clubs, list):
        raise SettingsError("[medals] closed_clubs must be a list of club names")
    clubs = tuple(dict.fromkeys(str(c).strip() for c in clubs if str(c).strip()))
    if competition == CLOSED and not clubs:
        raise SettingsError("[medals] a closed competition needs closed_clubs: the clubs in the closed category")
    return MedalSettings(
        guests_get_medals=_bool(data.get("guests_get_medals", False), "medals.guests_get_medals"),
        competition=competition, closed_clubs=clubs,
        ceremonies=choice("ceremonies", (OPEN, CLOSED, BOTH), OPEN),
        medals_for=choice("medals_for", (BOTH, OPEN, CLOSED), BOTH),
    )


def _display(data, settings):
    """The [display] table, checked."""
    where = "[display]"
    enabled = _bool(data.get("enabled", False), "display.enabled")
    if not enabled:
        return DisplaySettings()
    clubs = data.get("clubs", [])
    if not isinstance(clubs, list):
        raise SettingsError(f"{where} clubs must be a list of club names")
    clubs = tuple(dict.fromkeys(str(c).strip() for c in clubs if str(c).strip()))
    day = data.get("day")
    if day not in (None, ""):
        names = {d.name.casefold(): d.name for d in settings.days}
        if str(day).strip().casefold() not in names:
            raise SettingsError(f"{where} day {day!r} isn't one of the competition days")
        day = names[str(day).strip().casefold()]
    else:
        day = None
    start = data.get("start")
    start = None if start in (None, "") else _clock(start, "display.start")

    def ranged(name, low, high, default=None, five=True):
        value = data.get(name, default)
        if value is None:
            return None
        value = _whole_number(value, f"display.{name}")
        if five:
            _five_minutes(value, f"display.{name}")
        if not low <= value <= high:
            raise SettingsError(f"{where} {name} must be between {low} and {high}, not {value}")
        return value

    minutes = ranged("minutes", *DISPLAY_MINUTES)
    per_club = ranged("minutes_per_club", *DISPLAY_MINUTES_PER_CLUB)
    if (minutes is None) == (per_club is None):
        raise SettingsError(f"{where} give either minutes (a fixed length) or minutes_per_club, not both or neither")
    warmup = ranged("warmup_minutes", *DISPLAY_WARMUP_MINUTES, default=0)
    warmup_per_club = ranged("warmup_minutes_per_club", *DISPLAY_WARMUP_PER_CLUB, five=False)
    if warmup and warmup_per_club is not None:
        raise SettingsError(f"{where} give either warmup_minutes or warmup_minutes_per_club, not both")
    if (per_club is not None or warmup_per_club is not None) and not clubs:
        raise SettingsError(f"{where} choose the clubs in the display, to work out its length per club")
    trampolines = settings.venue.trampolines

    def floor(name):
        value = data.get(f"{name}_floor", FLOOR_CLOSED)
        if value not in FLOOR_CHOICES:
            raise SettingsError(f"{where} {name}_floor must be one of {', '.join(FLOOR_CHOICES)}, not {value!r}")
        chosen = tuple(sorted({_whole_number(n, f"display.{name}_trampolines", minimum=1)
                               for n in data.get(f"{name}_trampolines", [])}))
        if any(n > trampolines for n in chosen):
            raise SettingsError(f"{where} {name}_trampolines must be trampoline numbers from 1 to {trampolines}")
        if value == FLOOR_FREE_BOUNCING and not chosen:
            raise SettingsError(f"{where} {name}_floor is free bouncing, so say which trampolines in "
                                f"{name}_trampolines")
        return value, chosen if value == FLOOR_FREE_BOUNCING else ()

    setup_floor, setup_trampolines = floor("setup")
    warmup_floor, warmup_trampolines = floor("warmup")
    setdown_floor, setdown_trampolines = floor("setdown")
    choice = data.get("judge_choice", DISPLAY_RANDOM)
    if choice not in (DISPLAY_RANDOM, DISPLAY_BLANK):
        raise SettingsError(f"{where} judge_choice must be \"{DISPLAY_RANDOM}\" or \"{DISPLAY_BLANK}\"")
    display = DisplaySettings(
        enabled=True, clubs=clubs, day=day, start=start, minutes=minutes, minutes_per_club=per_club,
        warmup_minutes=warmup or 0, warmup_minutes_per_club=warmup_per_club,
        setup=DisplayPhase(ranged("setup_minutes", *DISPLAY_JOB_MINUTES, default=0), setup_floor, setup_trampolines),
        warmup_floor=warmup_floor, warmup_trampolines=warmup_trampolines,
        setdown=DisplayPhase(ranged("setdown_minutes", *DISPLAY_JOB_MINUTES, default=0), setdown_floor,
                             setdown_trampolines),
        judges=_whole_number(data.get("judges", 3), "display.judges", minimum=1),
        judge_choice=choice,
        head_judge=str(data.get("head_judge") or HEAD_JUDGE_AUTO).strip(),
        judge_seed=_whole_number(data.get("judge_seed", 0), "display.judge_seed"),
    )
    if display.judges > 15:
        raise SettingsError(f"{where} judges must be 15 or fewer, not {display.judges}")
    return display


def display_phases(display, start):
    """
    (start, end, activity, phase) for the display's parts, the display itself
    starting at `start`. Parts with no time are left out.
    """
    parts = []
    t = start - display.warmup - display.setup.minutes
    for activity, phase in (("Display set-up", display.setup), ("Display warm-up", display.warmup_phase),
                            ("Display", DisplayPhase(display.length)),
                            ("Display set-down", display.setdown)):
        if phase.minutes:
            parts.append((t, t + phase.minutes, activity, phase))
        t += phase.minutes
    return parts


def panel_name(kind, number):
    """A panel's name in a fix, such as "Trampoline 2"."""
    return f"{kind} {number}"


def _fixed(data, settings):
    """The [[fixed]] blocks, checked against the days and panels."""
    fixes, seen = [], set()
    days = {day.name.casefold(): day.name for day in settings.days}
    venue = settings.venue
    panels = {panel_name(kind, n).casefold(): panel_name(kind, n) for kind, count in
              (("Trampoline", venue.trampolines), ("DMT", venue.dmt_panels), ("Tumbling", venue.tumbling_panels))
              for n in range(1, count + 1)}
    fixed_days = {name.casefold(): day.name for day in settings.days for name in day.classes}
    for number, block in enumerate(data, start=1):
        name = str(block.get("class") or "").strip()
        where = f"[[fixed]] {name or number}"
        if not name:
            raise SettingsError(f"[[fixed]] block {number} needs a class, such as \"Novice Men\"")
        if name.casefold() in seen:
            raise SettingsError(f"{where}: this class is fixed twice. Put everything in one [[fixed]] block")
        seen.add(name.casefold())
        unknown = set(block) - {"class", "day", "start", "not_before", "not_after", "time_is", "panel", "after",
                                "after_how"}
        if unknown:
            raise SettingsError(f"{where}: unknown setting {sorted(unknown)[0]!r}")
        day = block.get("day")
        if day not in (None, ""):
            if str(day).strip().casefold() not in days:
                raise SettingsError(f"{where}: day {day!r} isn't one of the competition days")
            day = days[str(day).strip().casefold()]
            if fixed_days.get(name.casefold(), day) != day:
                raise SettingsError(f"{where}: [[days]] {fixed_days[name.casefold()]} already has this class")
        else:
            day = None
        times = {}
        for key in ("start", "not_before", "not_after"):
            value = block.get(key)
            times[key] = None if value in (None, "") else _clock(value, f"fixed.{key}")
        if times["start"] and (times["not_before"] or times["not_after"]):
            raise SettingsError(f"{where}: give an exact start, or not_before and not_after, not both")
        if times["not_before"] and times["not_after"] and minutes_of(times["not_before"]) > minutes_of(
                times["not_after"]):
            raise SettingsError(f"{where}: not_before must be before not_after")
        time_is = block.get("time_is", TIME_IS_COMPETING)
        if time_is not in (TIME_IS_COMPETING, TIME_IS_WARMUP):
            raise SettingsError(f"{where}: time_is must be \"{TIME_IS_COMPETING}\" or \"{TIME_IS_WARMUP}\"")
        panel = block.get("panel")
        if panel not in (None, ""):
            text = re.sub(r"\s*\(ultimate\)\s*$", "", str(panel).strip(), flags=re.IGNORECASE)
            if text.casefold() not in panels:
                raise SettingsError(f"{where}: panel {panel!r} isn't at the venue. Use one of: "
                                    f"{', '.join(panels.values())}")
            panel = panels[text.casefold()]
        else:
            panel = None
        after = str(block.get("after") or "").strip() or None
        after_how = block.get("after_how", AFTER_LATER)
        if after_how not in (AFTER_NEXT, AFTER_LATER):
            raise SettingsError(f"{where}: after_how must be \"{AFTER_NEXT}\" or \"{AFTER_LATER}\"")
        if after and after.casefold() == name.casefold():
            raise SettingsError(f"{where}: a class can't follow itself")
        if after and after_how == AFTER_NEXT and (times["start"] or panel):
            raise SettingsError(f"{where}: straight after {after} sets its time and panel, so leave out start "
                                "and panel")
        fixes.append(FixedClass(name, day, times["start"], times["not_before"], times["not_after"], time_is,
                                panel, after, after_how))
    return tuple(fixes)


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
# Set-up and the final set-down can take up to 3 hours (agreed 18 December 2026).
TIMING_RANGES = {"setup_minutes": (5, 180), "setdown_minutes": (5, 180), "medal_ceremony_minutes": (30, 60)}
# The Elite Walkout: 0 for none, otherwise 5 to 15 minutes (agreed 18 December 2026).
WALKOUT_MINUTES = (5, 15)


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
    walkout = values["elite_walkout_minutes"]
    if walkout and not WALKOUT_MINUTES[0] <= walkout <= WALKOUT_MINUTES[1]:
        raise SettingsError(f"[timings] elite_walkout_minutes must be 0 for no walkout, or between "
                            f"{WALKOUT_MINUTES[0]} and {WALKOUT_MINUTES[1]} minutes, not {walkout}")
    for name in ("break_earliest", "break_latest"):
        values[name] = _clock(data.get(name, getattr(defaults, name)), f"timings.{name}")
    if minutes_of(values["break_earliest"]) > minutes_of(values["break_latest"]):
        raise SettingsError("[timings] break_earliest must be before break_latest")
    return TimingSettings(**values)


def _days(data, competition=None):
    competition = competition or {}
    if data is None:
        days = (DaySettings(),)
    elif not data:
        raise SettingsError("[[days]] needs at least one day")
    else:
        days = _read_days(data)
    _check_consecutive(days, competition)
    return _with_dates(days, competition.get("first_date"))


def _read_days(data):
    days = []
    previous = None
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
        setdown = _between_days_setdown(day, where, last=number == len(data))
        setup = _setup(day, where, previous)
        previous = DaySettings(
            name=str(day["name"]).strip(),
            start=start,
            end=end,
            has_break=has_break,
            break_start=None if break_start in (None, "") else _clock(break_start, f"{where}.break_start"),
            classes=tuple(str(c).strip() for c in day.get("classes", [])),
            **setup,
            **setdown,
        )
        days.append(previous)
    names = [day.name.casefold() for day in days]
    if len(set(names)) != len(names):
        raise SettingsError("[[days]] each day needs a different name")
    return tuple(days)


# How long a set-up or an end-of-day job can take (agreed 18 December 2026).
JOB_MINUTES = (5, 180)


def _job_minutes(day, name, where):
    """A day's own length for set-up or an end-of-day job, or None for the [timings] default."""
    minutes = day.get(name)
    if minutes is None:
        return None
    minutes = _whole_number(minutes, f"{where}.{name}")
    _five_minutes(minutes, f"{where}.{name}")
    low, high = JOB_MINUTES
    if not low <= minutes <= high:
        raise SettingsError(f"[[days]] {day['name']}: {name} must be between {low} and {high}, not {minutes}")
    return minutes


def _between_days_setdown(day, where, last):
    """A day's end-of-day job, as DaySettings fields: whether the trampolines are set down before the next day."""
    keys = ("setdown", "setdown_minutes", "setdown_kind", "setdown_label", "setdown_when")
    if last:
        if any(key in day for key in keys):
            raise SettingsError(f"[[days]] {day['name']}: the last day always ends with set-down, so leave out "
                                "setdown here. Its length is [timings] setdown_minutes")
        return {}
    setdown = _bool(day.get("setdown", False), f"{where}.setdown")
    if not setdown:
        used = [key for key in keys[1:] if key in day]
        if used:
            raise SettingsError(f"[[days]] {day['name']}: {used[0]} is only used with setdown = true")
        return {}
    kind = day.get("setdown_kind", "full")
    if kind not in SETDOWN_KINDS:
        raise SettingsError(f"[[days]] {day['name']}: setdown_kind must be one of {', '.join(SETDOWN_KINDS)}, "
                            f"not {kind!r}")
    when = day.get("setdown_when", SETDOWN_DURING)
    if when not in (SETDOWN_DURING, SETDOWN_AFTER):
        raise SettingsError(f"[[days]] {day['name']}: setdown_when must be \"{SETDOWN_DURING}\" or "
                            f"\"{SETDOWN_AFTER}\", not {when!r}")
    label = str(day.get("setdown_label") or "").strip() or None
    return {"setdown": True, "setdown_minutes": _job_minutes(day, "setdown_minutes", where),
            "setdown_kind": kind, "setdown_label": label, "setdown_when": when}


def _setup(day, where, previous):
    """
    A day's set-up, as DaySettings fields. `previous` is the day before, or
    None for the first day. true and false are still read: false means done
    the day before on the first day, and not needed on a later one.
    """
    value = day.get("setup")
    if not isinstance(value, (bool, type(None))) and value not in SETUP_CHOICES:
        raise SettingsError(f"[[days]] {day['name']}: setup must be one of {', '.join(SETUP_CHOICES)}, "
                            f"not {value!r}")
    minutes = _job_minutes(day, "setup_minutes", where)
    value = setup_choice(DaySettings(setup=value), previous)
    if minutes is not None and value != SETUP_DURING:
        raise SettingsError(f"[[days]] {day['name']}: setup_minutes is only used with setup = \"{SETUP_DURING}\"")
    return {"setup": value, "setup_minutes": minutes}


def weekday_gaps(names):
    """
    (day, next day) pairs that aren't one day apart, when every name is a
    day of the week. Sunday to Monday counts as one day apart.
    """
    index = [_weekday(name) for name in names]
    if None in index:
        return []
    return [(a, b) for a, b, i, j in zip(names, names[1:], index, index[1:]) if (j - i) % 7 != 1]


def _weekday(name):
    """0 for Monday to 6 for Sunday, or None for a name that isn't a day of the week."""
    folded = str(name).strip().casefold()
    return next((i for i, day in enumerate(WEEKDAYS) if day.casefold() == folded), None)


def _check_consecutive(days, competition):
    gaps = weekday_gaps([day.name for day in days])
    allowed = _bool(competition.get("days_not_consecutive", False), "competition.days_not_consecutive")
    if gaps and not allowed:
        pairs = ", ".join(f"{a} to {b}" for a, b in gaps)
        raise SettingsError(f"The competition days are not all consecutive ({pairs}). If that is right, set "
                            "[competition] days_not_consecutive = true")


def _with_dates(days, first_date):
    """
    The days with their dates, from the first day's date. Days named after
    days of the week fall on the next such day; other days follow on.
    """
    if first_date in (None, ""):
        return days
    try:
        first = date.fromisoformat(str(first_date))
    except ValueError:
        raise SettingsError(f"[competition] first_date must be a date such as \"2027-03-13\", not {first_date!r}")
    weekday = _weekday(days[0].name)
    if weekday is not None and weekday != first.weekday():
        raise SettingsError(f"[competition] first_date {first:%d %B %Y} is a {WEEKDAYS[first.weekday()]}, but the "
                            f"first day is {days[0].name}")
    return tuple(replace(day, date=when.isoformat())
                 for day, when in zip(days, day_dates([day.name for day in days], first)))


def day_dates(names, first):
    """
    The date of each day, from the first day's date. A day named after a day
    of the week falls on the next such day; any other day follows on.
    """
    dates = [first]
    for before, this in zip(names, names[1:]):
        a, b = _weekday(before), _weekday(this)
        dates.append(dates[-1] + timedelta(days=(b - a) % 7 or 7 if None not in (a, b) else 1))
    return dates


def day_title(day):
    """A day's name with its date, if known: "Saturday 13 March 2027"."""
    if day.date is None:
        return day.name
    when = date.fromisoformat(day.date)
    return f"{day.name} {when.day} {when:%B %Y}"


def needs_setup(day, previous=None):
    """
    Whether `day` has set-up on the timetable. Set-up done before the day, or
    not needed because the trampolines stayed up, isn't on it. `previous` is
    is the day before, or None for the first day.
    """
    return setup_choice(day, previous) == SETUP_DURING


def setup_choice(day, previous=None):
    """
    "during", "before" or "none" for `day`'s set-up, after `previous` (None for
    the first day). With no choice made, the first day has set-up and a later
    day has it only after an end-of-day job. false means done the day before
    on the first day, and not needed on a later one.
    """
    value = day.setup
    if value is None:
        return SETUP_DURING if previous is None or previous.setdown else SETUP_NONE
    if isinstance(value, bool):
        return SETUP_DURING if value else (SETUP_BEFORE if previous is None else SETUP_NONE)
    return value


def setup_minutes(timings, day, previous=None):
    """How long set-up takes at the start of `day`, on the timetable."""
    if not needs_setup(day, previous):
        return 0
    return timings.setup_minutes if day.setup_minutes is None else day.setup_minutes


def previous_day(day, days):
    """The day before `day` in `days`, or None for the first day."""
    index = list(days).index(day)
    return days[index - 1] if index else None


def setdown_minutes(timings, day, last_day=False):
    """
    How long set-down takes at the end of `day`, on the timetable. The last
    day always ends with set-down. Other days only do if the organisers say
    so, which is unusual, and a job after the day isn't on the timetable.
    """
    if last_day:
        return timings.setdown_minutes
    if not day.setdown or day.setdown_when != SETDOWN_DURING:
        return 0
    return timings.setdown_minutes if day.setdown_minutes is None else day.setdown_minutes


def off_timetable_jobs(day, previous=None):
    """
    (before, after) notes for jobs on `day` that take no competition time:
    set-up done before the day, and an end-of-day job done after it.
    """
    before = f"Set-up done before {day.name}" if setup_choice(day, previous) == SETUP_BEFORE else None
    after = None
    if day.setdown and day.setdown_when == SETDOWN_AFTER:
        after = f"{day.setdown_activity} after {day.name}, once competing is over"
    return before, after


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


def display_start(day, settings):
    """
    When the display itself starts on `day`, in minutes, or None if it isn't
    on that day. With no start time it goes at the end of the day, just
    before set-down (and, on the last day, the medal ceremony).
    """
    display = settings.display
    if settings.display_day is None or settings.display_day.name != day.name:
        return None
    if display.start is not None:
        return minutes_of(display.start)
    last = day == settings.days[-1]
    end = minutes_of(day.end) - setdown_minutes(settings.timings, day, last)
    if last:
        end -= settings.timings.medal_ceremony_minutes
    return end - display.setdown.minutes - display.length


def display_blocked(day, settings):
    """(start, end) stretches of `day` when the display keeps flights off the floor."""
    start = display_start(day, settings)
    if start is None:
        return []
    return [(s, e) for s, e, _, phase in display_phases(settings.display, start) if phase.floor != FLOOR_COMPETING]


def _check_display_fits(settings):
    day = settings.display_day
    if day is None:
        return
    display = settings.display
    if display.length <= 0:
        raise SettingsError("[display] the display needs a length")
    start = display_start(day, settings)
    first = minutes_of(day.start) + setup_minutes(settings.timings, day, previous_day(day, settings.days))
    phases = display_phases(display, start)
    last = day == settings.days[-1]
    latest = minutes_of(day.end) - setdown_minutes(settings.timings, day, last) - (
        settings.timings.medal_ceremony_minutes if last else 0)
    if phases[0][0] < first or phases[-1][1] > latest:
        raise SettingsError(f"The display ({display.total} minutes with its set-up, warm-up and set-down) doesn't "
                            f"fit {day.name} between {_clock_text(first)} and {_clock_text(latest)}. "
                            "Change its start time or lengths")


def _clock_text(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _check_days_fit(settings):
    """Each day must have room for set-up, warm-up, the break, set-down and, on the last day, the medals."""
    _check_display_fits(settings)
    for day in settings.days:
        length = minutes_of(day.end) - minutes_of(day.start)
        last = day == settings.days[-1]
        fixed = non_competing_minutes(settings.timings, day, last_day=last,
                                      previous=previous_day(day, settings.days))
        fixed += sum(e - s for s, e in display_blocked(day, settings))
        if length <= fixed:
            ceremony = (", set-down and the medal ceremony" if last
                        else (f", {day.setdown_activity.lower()}" if setdown_minutes(settings.timings, day) else ""))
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
