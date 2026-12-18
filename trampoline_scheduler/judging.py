"""
Judging panels: who judges each flight group, in which role.

Rules (see docs/Scheduling_Rules.md):
- A flight group keeps the same judges, each in one role, for all of its
  flights. A judge is on the panel from judge_assembly_minutes before the
  group's first flight competes to its last flight's end. Flight warm-ups
  between its flights are included.
- Nobody judges their own class, or a merged flight that includes it.
- Nobody judges two panels at once, or judges while their own flight warms up
  or competes. Judging straight after competing is fine.
- Judges must be available that day.
- Where possible, every judge gets a break: at least judge_break_minutes off,
  while panels are running, outside the lunch break. Competing isn't a break.
  Nobody needs one while they are busy (judging and competing) for less than
  BREAK_NEEDED_AFTER minutes that day, and a judge marked pref_all_day = 1
  never does.

How judges are chosen:
- Roles are filled in order: every CJP, then every DD, Execution, HD,
  Desync, Time of Flight, Marshal and the scorekeepers. So CJPs are the most
  likely to be fully qualified, then DDs, then Execution, then HD. Within a
  role, the group with the fewest possible judges goes first.
- For each place, the judge with the best score is chosen:
  - organiser preferences: Always first, then Prefer; Last resort only once
    everything else has been tried, and Never not at all
  - with the goal "fewest_judges", judges already judging that day first, so
    as few people as possible are used; otherwise the least busy first
  - a judge whose own preferred role matches
  - a judge who isn't far above the level needed, saving the top judges for
    the top levels
- When no judge can be found, the scheduler tries again, in this order:
  1. a qualified judge, even if that leaves them without a break
  2. a judge one level below, then two, and so on (CJP, DD and Execution).
     For roles without a level, someone who didn't sign up for the role.
  Each of these is flagged. A place nobody can fill is left empty and
  reported.
- Competitors who judge later that day are moved to the front of their flight,
  so they're free as soon as possible.
"""

from dataclasses import dataclass, field
from .eligibility import can_fill
from .levels import LEVEL_NAMES
from .preferences import (
    ALWAYS, CHOICES, LAST_RESORT, NEVER, PREFER, load_preferences, resolve_preferences,
)
from .settings import FEWEST_JUDGES, PANEL_ROLES, Settings
from .timetable import afternoon_start, apply_competing_order, clock

# Roles in the order they're filled.
ROLE_ORDER = ("cjp", "dd", "execution", "hd", "desync", "time_of_flight", "marshal",
              "manual_scorekeeper", "digital_scorekeeper")

# Roles with a level on the shared scale.
LEVELLED = {"cjp": "chair", "dd": "difficulty", "execution": "execution"}

# The organiser preference column for each role.
PREFERENCE_FOR_ROLE = {
    "cjp": "pref_judge_chair",
    "dd": "pref_judge_difficulty",
    "execution": "pref_judge_form",
    "hd": "pref_judge_hd",
    "time_of_flight": "pref_judge_time",
    "desync": "pref_judge_synchro",
    "marshal": "pref_marshal",
    "manual_scorekeeper": "pref_recorder",
    "digital_scorekeeper": "pref_recorder",
}
PREFERENCE_FOR_DISCIPLINE = {"DMT": "pref_judge_dmt", "TUM": "pref_judge_tum"}
ALL_DAY = "pref_all_day"

# TrampOnline's "prefer_tri" answers, matched to roles.
OWN_PREFERENCE = {
    "chair": "cjp", "difficulty": "dd", "execution": "execution", "hd": "hd",
    "recorder": ("manual_scorekeeper", "digital_scorekeeper"), "marshal": "marshal",
}

PREFERENCES_FILE = "judge_preferences.csv"  # Or judge_preferences.xlsx.
ANY_ROLE = "pref_judging"

__all__ = ["load_preferences"]  # Still offered here, as before.

# A judge busy for less than this in a day doesn't need a break.
BREAK_NEEDED_AFTER = 120


@dataclass
class Place:
    """One place on one flight group's panel."""

    day: str
    group: object  # FlightGroup
    panel: object  # timetable.Panel
    role: str
    start: int
    end: int
    judge: object = None  # Person, or None if nobody could be found
    levels_below: int = 0   # How far below the needed level the judge is.
    not_signed_up: bool = False  # For a role without a level: they didn't sign up for it.
    no_break: bool = False  # Taking this place left the judge without a break.
    preference: str | None = None  # The organisers' choice for this judge and role, None for Normal.

    @property
    def needed_level(self):
        return self.group.judge_level

    @property
    def note(self):
        notes = []
        if self.judge is None:
            notes.append("Nobody available")
        if self.levels_below:
            notes.append(f"{self.levels_below} level{'s' if self.levels_below > 1 else ''} below "
                         f"{LEVEL_NAMES[self.needed_level]}")
        if self.not_signed_up:
            notes.append("Not signed up for this role")
        if self.no_break:
            notes.append("Leaves the judge without a break")
        if self.preference == LAST_RESORT:
            notes.append("Marked last resort")
        return "; ".join(notes)


@dataclass
class JudgingPlan:
    settings: Settings
    places: list
    notes: list = field(default_factory=list)  # (issue, detail)

    def places_on(self, day):
        return [p for p in self.places if p.day == day]

    def judges_on(self, day):
        """Everyone judging on `day`, in the order they were first given a place."""
        seen = {}
        for place in sorted(self.places_on(day), key=lambda p: (p.start, p.panel.number)):
            if place.judge is not None:
                seen.setdefault(place.judge.key, place.judge)
        return list(seen.values())

    @property
    def unfilled(self):
        return [p for p in self.places if p.judge is None]

    @property
    def flagged(self):
        return [p for p in self.places if p.judge is not None and p.note]


def _overlaps(a_start, a_end, b_start, b_end):
    return a_start < b_end and b_start < a_end


def _active_windows(day_plan, settings):
    """The parts of the day when panels are running, outside the lunch break."""
    if not day_plan.flights:
        return []
    first = min(f.warmup_start for f in day_plan.flights)
    last = day_plan.last_end
    if day_plan.break_start is None:
        return [(first, last)]
    return [(first, day_plan.break_start), (afternoon_start(day_plan, settings), last)]


def _merged(intervals):
    """Overlapping (start, end) intervals joined together."""
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _has_break(busy, windows, minutes):
    """
    Whether the judge has `minutes` in a row free in one of the windows, or is
    busy for so little of the day that they don't need a break. The lunch
    break, between the two windows, doesn't count as busy, even on a panel
    split around it.
    """
    counted = busy
    if len(windows) == 2:
        lunch_start, lunch_end = windows[0][1], windows[1][0]
        counted = [part for s, e in busy for part in ((s, min(e, lunch_start)), (max(s, lunch_end), e))
                   if part[1] > part[0]]
    if sum(e - s for s, e in _merged(counted)) < BREAK_NEEDED_AFTER:
        return True
    for start, end in windows:
        times = sorted((max(s, start), min(e, end)) for s, e in busy if s < end and e > start)
        cursor = start
        for s, e in times:
            if s - cursor >= minutes:
                return True
            cursor = max(cursor, e)
        if end - cursor >= minutes:
            return True
    return False


class _DayJudging:
    """Everything needed to fill one day's panels."""

    def __init__(self, day_plan, people, settings, preferences):
        self.day = day_plan.day.name
        self.settings = settings
        self.preferences = preferences
        self.windows = _active_windows(day_plan, settings)
        self.judges = [p for p in people.values()
                       if p.judging is not None and p.judging.available_on(self.day)]
        self.busy = {}       # person key -> [(start, end)] judging and competing
        self.competing = {}  # person key -> [(start, end)]
        for flight in day_plan.flights:
            for entry in flight.entries:
                for key in entry.person_keys:
                    self.competing.setdefault(key, []).append((flight.warmup_start, flight.end))
                    self.busy.setdefault(key, []).append((flight.warmup_start, flight.end))
        self.judged = {}     # person key -> places taken today
        # Whether anyone is kept to a last resort.
        self.any_strong_x = any(LAST_RESORT in values.values() for values in preferences.values())

    def free(self, person, start, end):
        return not any(_overlaps(start, end, s, e) for s, e in self.busy.get(person.key, ()))

    def keeps_break(self, person, start, end):
        if not self.settings.judging.judge_breaks:
            return True
        if self.preferences.get(person.key, {}).get(ALL_DAY):
            return True
        busy = self.busy.get(person.key, []) + [(start, end)]
        return _has_break(busy, self.windows, self.settings.judging.judge_break_minutes)

    def preference(self, person, place):
        """
        The organisers' choice for this judge in this place, or None for
        Normal. Never wins, then Last resort, then Always, then Prefer.
        """
        prefs = self.preferences.get(person.key, {})
        values = {prefs.get(ANY_ROLE), prefs.get(PREFERENCE_FOR_ROLE[place.role]),
                  prefs.get(PREFERENCE_FOR_DISCIPLINE.get(place.group.discipline))}
        return next((choice for choice in (NEVER, LAST_RESORT, ALWAYS, PREFER) if choice in values), None)

    def never(self, person, place):
        return self.preference(person, place) == NEVER

    def last_resort(self, person, place):
        """Only used once every other way of filling the place has been tried."""
        return self.preference(person, place) == LAST_RESORT

    def score(self, person, place, level):
        """Lower is better."""
        score = 0
        preference = self.preference(person, place)
        if preference == ALWAYS:
            score -= 10 ** 6
        elif preference == PREFER:
            score -= 100
        taken = len(self.judged.get(person.key, ()))
        if self.settings.judging.goal == FEWEST_JUDGES:
            score -= 50 if taken else 0
        else:
            score += 15 * taken
        own = OWN_PREFERENCE.get((person.judging.preferred_role or "").casefold())
        if own == place.role or (isinstance(own, tuple) and place.role in own):
            score -= 10
        if place.role in LEVELLED:
            judge_level = getattr(person.judging, LEVELLED[place.role]) or 0
            score += 5 * max(judge_level - level, 0)
        return (score, person.name, person.club)

    def candidates(self, place, on_panel, level, signed_up=True):
        group = place.group
        for person in self.judges:
            if person.key in group.competitors or person.key in on_panel:
                continue
            if not self.free(person, place.start, place.end):
                continue
            if signed_up:
                if not can_fill(person, place.role, group.discipline, level, self.settings):
                    continue
            elif can_fill(person, place.role, group.discipline, group.judge_level, self.settings):
                continue  # Already tried as qualified.
            yield person

    def fill(self, place, on_panel):
        """Choose a judge for `place`, trying the fallbacks in order."""
        needed = place.group.judge_level
        attempts = [(needed, True, True), (needed, True, False)]
        if place.role in LEVELLED:
            lowest = 1 if self.settings.judging.allow_below_level else needed
            for level in range(needed - 1, lowest - 1, -1):
                attempts += [(level, True, True), (level, True, False)]
        else:
            attempts += [(needed, False, True), (needed, False, False)]

        # Judges marked X strongly are only tried once everything else has been.
        tries = [(attempt, False) for attempt in attempts]
        if self.any_strong_x:
            tries += [(attempt, True) for attempt in attempts]
        for (level, signed_up, keep_break), strong_x in tries:
            options = [p for p in self.candidates(place, on_panel, level, signed_up)
                       if (not keep_break or self.keeps_break(p, place.start, place.end))
                       and not self.never(p, place) and self.last_resort(p, place) == strong_x]
            if not options:
                continue
            judge = min(options, key=lambda p: self.score(p, place, level))
            place.judge = judge
            place.levels_below = needed - level
            place.not_signed_up = not signed_up
            place.no_break = not keep_break and not self.keeps_break(judge, place.start, place.end)
            place.preference = self.preference(judge, place)
            self.busy.setdefault(judge.key, []).append((place.start, place.end))
            self.judged.setdefault(judge.key, []).append(place)
            on_panel.add(judge.key)
            return

    def possible(self, place):
        """How many judges could ever take this place, for filling the hardest first."""
        level = place.group.judge_level
        return sum(1 for p in self.judges
                   if p.key not in place.group.competitors
                   and can_fill(p, place.role, place.group.discipline, level, self.settings))


def _day_places(day_plan, settings):
    """Every place on every panel of the day. Judges start when they assemble."""
    places = []
    by_group = {}
    for flight in day_plan.flights:
        by_group.setdefault(id(flight.group), []).append(flight)
    for flights in by_group.values():
        group = flights[0].group
        start = min(f.start for f in flights) - settings.judging.judge_assembly_minutes
        end = max(f.end for f in flights)
        for role, count in group.panel.items():
            places += [Place(day_plan.day.name, group, flights[0].panel, role, start, end) for _ in range(count)]
    return places


def _front_load_judges(day_plan, judged):
    """
    Move competitors who judge later that day to the front of their flight.
    A competitor in two places at once stays first or last, as the timetable
    fixed them.
    """
    for flight in day_plan.flights:
        def judges_later(entry):
            return any(any(place.start >= flight.end for place in judged.get(key, ()))
                       for key in entry.person_keys)
        entries = flight.group.flights[flight.number - 1]
        entries.sort(key=lambda entry: not judges_later(entry))
    apply_competing_order(day_plan.flights)


def fill_day(day_plan, people, settings, preferences=None):
    """Fill one day's judging places. Returns (places, {person key: places taken})."""
    day = _DayJudging(day_plan, people, settings, resolve_preferences(preferences or {}, people))
    places = _day_places(day_plan, settings)
    possible = {id(p): day.possible(p) for p in places}
    places.sort(key=lambda p: (ROLE_ORDER.index(p.role), possible[id(p)], p.start, p.group.name))
    on_panel = {}
    for place in places:
        day.fill(place, on_panel.setdefault(id(place.group), set()))
    return places, day.judged


def judging_penalty(places, settings):
    """
    How badly a day's panels are filled, lower being better. Used to choose
    between timetables that all fit.

    An empty place is worst, then each level a judge is below the level
    needed (CJP counting most, then DD, then Execution), then a judge not
    signed up for their role, then a judge left without a break. With
    "fewest_judges", every person judging counts a little too.
    """
    weights = {"cjp": 400, "dd": 300, "execution": 200}
    penalty = 0
    for place in places:
        if place.judge is None:
            penalty += 10_000
            continue
        penalty += weights.get(place.role, 100) * place.levels_below
        penalty += 100 if place.not_signed_up else 0
        penalty += 30 if place.no_break else 0
    if settings.judging.goal == FEWEST_JUDGES:
        penalty += 5 * len({p.judge.key for p in places if p.judge is not None})
    return penalty


SCOREKEEPERS = ("manual_scorekeeper", "digital_scorekeeper")


class Staffing:
    """
    A quick check, while the timetable is built, that panels running at the
    same time can all be staffed, so flights go as early as the judges allow.

    For each role, the places on the panels running at once are compared with
    the qualified judges free then (available that day and not competing).
    Hall's rule is checked on each group's own pool: the places that only
    judges from that pool can take must not outnumber it. A shortage a group
    would have even on its own, such as too few Elite-Pro judges, doesn't
    stop it running alongside others. Breaks and the exact choice of judges
    are left to fill_day.
    """

    def __init__(self, people, settings, day_name):
        self.settings = settings
        judges = [p for p in people.values() if p.judging is not None and p.judging.available_on(day_name)]
        self.judges = judges
        self.bit = {p.key: 1 << i for i, p in enumerate(judges)}
        self._needs = {}

    def mask(self, keys):
        result = 0
        for key in keys:
            result |= self.bit.get(key, 0)
        return result

    def needs(self, group):
        """[(role, places, mask of judges who could take them)] for the group's panel."""
        if id(group) not in self._needs:
            needs = []
            for role, count in group.panel.items():
                if count:
                    mask = self.mask(p.key for p in self.judges if p.key not in group.competitors
                                     and can_fill(p, role, group.discipline, group.judge_level, self.settings))
                    needs.append((role, count, mask))
            self._needs[id(group)] = needs
        return self._needs[id(group)]

    def shortage(self, groups, free):
        """How many places short the groups running at once are, with `free` judges."""
        by_role = {}
        seats, anyone = 0, 0
        for group in groups:
            for role, count, mask in self.needs(group):
                mask &= free
                by_role.setdefault(role, []).append((count, mask))
                if role in SCOREKEEPERS:  # "Either" recorders can take both, so check them together too.
                    by_role.setdefault("scorekeepers", []).append((count, mask))
                seats += count
                anyone |= mask
        # Everyone holds one place at a time: every place against everyone who could take one.
        short = max(0, seats - anyone.bit_count())
        for items in by_role.values():
            union = 0
            for _, mask in items:
                union |= mask
            short += max(0, sum(c for c, _ in items) - union.bit_count())
            for _, pool in items:
                places = sum(c for c, mask in items if mask & ~pool == 0)
                short += max(0, places - pool.bit_count())
        return short

    def tracker(self):
        return _StaffingTracker(self)


class _StaffingTracker:
    """The panels placed so far in one timetable, for Staffing."""

    def __init__(self, staffing):
        self.staffing = staffing
        self.everyone = (1 << len(staffing.judges)) - 1
        self.panels = []     # (group, judges' start, judges' end)
        self.competing = []  # (start, end, mask of judges competing)

    def _window(self, intervals):
        assembly = self.staffing.settings.judging.judge_assembly_minutes
        return intervals[0][1] - assembly, intervals[-1][2]

    def _competing(self, group, intervals):
        return [(warmup_start, end, self.staffing.mask(key for entry in flight for key in entry.person_keys))
                for flight, (warmup_start, _, end) in zip(group.flights, intervals)]

    def fits(self, group, intervals):
        """Whether the group's panel can be staffed at these times without leaving the others short."""
        start, end = self._window(intervals)
        running = [(g, s, e) for g, s, e in self.panels if s < end and start < e]
        if not running:
            return True
        competing = [c for c in self.competing if c[0] < end and start < c[1]] + self._competing(group, intervals)
        cuts = sorted({start, end} | {t for _, s, e in running for t in (s, e) if start < t < end}
                      | {t for s, e, _ in competing for t in (s, e) if start < t < end})
        for a, b in zip(cuts, cuts[1:]):
            others = [g for g, s, e in running if s < b and a < e]
            if not others:
                continue
            busy = 0
            for s, e, mask in competing:
                if s < b and a < e:
                    busy |= mask
            free = self.everyone & ~busy
            shortage = self.staffing.shortage
            if shortage(others + [group], free) > shortage(others, free) + shortage([group], free):
                return False
        return True

    def add(self, group, intervals):
        self.panels.append((group, *self._window(intervals)))
        self.competing += self._competing(group, intervals)


def day_staffing(people, settings):
    """A function giving a day's Staffing, for the timetable to place flights with."""
    def staffing(day):
        return Staffing(people, settings, day.name)
    return staffing


def day_rater(people, settings, preferences=None):
    """A function giving a day plan's judging_penalty, for the timetable to choose with."""
    def rate(day_plan):
        places, _ = fill_day(day_plan, people, settings, preferences)
        return judging_penalty(places, settings)
    return rate


def assign_judges(timetable, people, preferences=None):
    """Fill every judging place on every day of the timetable."""
    settings = timetable.settings
    preferences = resolve_preferences(preferences or {}, people)
    plan = JudgingPlan(settings, [])

    for day_plan in timetable.days:
        if not day_plan.flights:
            continue
        places, judged = fill_day(day_plan, people, settings, preferences)
        _front_load_judges(day_plan, judged)
        plan.places += sorted(places, key=lambda p: (p.start, p.panel.number, ROLE_ORDER.index(p.role)))

    for place in plan.unfilled:
        plan.notes.append(("Place not filled", f"{place.day}: {PANEL_ROLES[place.role]} for {place.group.name} "
                                               f"at {clock(place.start)}"))
    for place in plan.flagged:
        plan.notes.append(("Check this judge", f"{place.day}: {place.judge.name} as {PANEL_ROLES[place.role]} "
                                               f"for {place.group.name}: {place.note}"))
    known = {p.key for p in people.values()}
    for key in preferences:
        if key not in known:
            who = f"judge id {key[1]}" if key[0] == "judge_id" else f"{key[0]} ({key[1]})"
            plan.notes.append(("Preference for someone not found", who))
    return plan


def panel_rows(plan):
    """One row per judging place, for 12_Judging_Panels.csv."""
    return [{
        "Day": place.day,
        "Panel": place.panel.name,
        "Flight Group": place.group.name,
        "Start": clock(place.start),
        "End": clock(place.end),
        "Role": PANEL_ROLES[place.role],
        "Judge": place.judge.name if place.judge else None,
        "Club": place.judge.club if place.judge else None,
        "Note": place.note or None,
    } for place in plan.places]


def judge_rows(plan, timetable):
    """One row per judge per day, for 13_Judges.csv. The rows for a day are its paid lunches."""
    rows = []
    settings = plan.settings
    for day_plan in timetable.days:
        day = day_plan.day.name
        windows = _active_windows(day_plan, settings)
        for judge in plan.judges_on(day):
            places = [p for p in plan.places_on(day) if p.judge is judge]
            competing = [(f.warmup_start, f.end) for f in day_plan.flights
                         for entry in f.entries if judge.key in entry.person_keys]
            busy = [(p.start, p.end) for p in places] + competing
            rows.append({
                "Day": day,
                "Name": judge.name,
                "Club": judge.club,
                "Panels": len(places),
                "Roles": "; ".join(f"{PANEL_ROLES[p.role]}: {p.group.name} ({clock(p.start)}-{clock(p.end)})"
                                   for p in sorted(places, key=lambda p: p.start)),
                "Minutes Judging": sum(p.end - p.start for p in places),
                "Has a Break": "Yes" if _has_break(busy, windows, settings.judging.judge_break_minutes) else "No",
                "Competes": "; ".join(sorted({f.group.name for f in day_plan.flights
                                              for entry in f.entries if judge.key in entry.person_keys})) or None,
            })
    return rows
