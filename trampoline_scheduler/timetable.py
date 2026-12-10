"""
The timetable: which flight group runs on which panel, and when.

Rules (see docs/Scheduling_Rules.md):
- Every time is on a 5-minute mark.
- A flight group's flights run back to back on one panel, so the same judges
  judge all of them. Each flight warms up on its panel straight before it
  competes.
- Nobody competes in two places at once: a competitor's flight, warm-up
  included, never overlaps another of their flights. As a last resort, once
  less time per competitor doesn't help either, two of a competitor's flights
  may overlap: they compete first in one and last in the other, so their own
  routines don't overlap. Their warm-ups should be apart too; if not, that is
  flagged as well.
- A single flight never runs across the break. A group's flights may be split
  around it, though it isn't preferred: the group's next flight goes first on
  the same panel after the break, with the same judges.
- Trampoline and synchro groups go on trampolines, DMT on DMT panels and
  tumbling on tumbling panels. Elite-Pro and Elite go on an Ultimate where
  possible, then Advanced. Lower levels go first.
- Competing time is minutes_per_competitor for each competitor, rounded up to
  5 minutes, and higher levels a little more than lower ones, up to
  max_flight_minutes for a flight, warm-up included.
- Everything goes as early in the day as it can, so spare time is left at the
  end for the delays real competitions have.
- The Elite Walkout: on a day with individual Elite or Elite-Pro and a break,
  the elites walk out straight after the break, and the first elite flight
  warms up straight after that. Ideally the elites then compete on their own;
  if not, other classes run alongside them; and only as a last resort do
  other classes carry on after them.
- [venue] trampolines_to_use sets the trampolines used:
  - "all" uses every trampoline, but with 4 or more keeps one free for free
    bouncing unless it's needed to fit the day
  - a number uses that many
  - "fewest" uses as few as fit, since every panel running at once needs its
    own judges
  DMT and tumbling always use all their panels.
- With the goal "fewest_judges", flights get preferred_minutes_per_competitor.
  Every allowed trampoline count is tried with it before going any lower.
  With "finish_earliest", flights get minutes_per_competitor.
- Each day's classes are chosen as described in assign_days.
"""

import math
import random
from dataclasses import dataclass, field

from .settings import (
    ALL_TRAMPOLINES, FEWEST_JUDGES, FEWEST_TRAMPOLINES, FREE_BOUNCING_FROM, Settings, minutes_of, previous_day,
    setdown_minutes, setup_minutes,
)

TRAMPOLINE, DMT, TUMBLING = "Trampoline", "DMT", "Tumbling"
PANEL_KIND = {"TRI": TRAMPOLINE, "TRS": TRAMPOLINE, "DMT": DMT, "TUM": TUMBLING}

# How much more time than minutes_per_competitor flights may be given. Only
# those up to the preferred time are tried, from the most to the least.
STRETCHES = (2.0, 1.75, 1.5, 1.25, 1.0)

# When flights are given more time, each level above Novice gets this much
# more again, so Elite-Pro gets 20% more than Novice.
LEVEL_BONUS = 0.04

ELITE = 5
ADVANCED = 4

# Elite and Elite-Pro flights warm up this much longer than the others, but
# never for longer than LONGEST_ELITE_WARMUP (agreed 10 December 2026).
ELITE_EXTRA_WARMUP = 5
LONGEST_ELITE_WARMUP = 20

# On the last day, with "fewest judges", flights are given a bit more time
# than the preferred time where the day has room for it (agreed 10 December
# 2026), in these steps of minutes per competitor, up to MOST_STRETCH times
# minutes_per_competitor: 3 minutes per competitor by default.
STRETCH_STEP_MINUTES = 0.25
MOST_STRETCH = 1.5

# What it costs a plan, set against judging_penalty, for each synchro flight
# running at the same time as an individual trampoline flight. Ideally they
# run apart. It costs more than a class alongside the elites, and less than
# one after them.
SYNCHRO_ALONGSIDE = 60

# What it costs a plan, set against judging_penalty, when the elites don't
# compete on their own: for each other flight running alongside the elites,
# and, more, for each other flight still running after them. An Execution
# judge one level below costs 200, so qualified panels still come first.
ALONGSIDE_ELITES = 40
AFTER_ELITES = 150

# How much the average flight's finishing time counts, beside the day's
# finishing time, so that panels fill from the start of the day.
EARLY_WEIGHT = 0.5

# How many of the best timetables for a day have their judges filled in, to
# choose the one whose panels work best, when judging is taken into account.
JUDGED_CANDIDATES = 25

# Orders to try placing groups in. The first is strictly lowest level first.
# The others shuffle levels within about two of each other, which keeps a
# sensible order but can get round clashes between shared competitors. The
# seeds are fixed, so the same files always give the same timetable.
ORDER_SEEDS = (None, 1, 2, 3, 4, 5, 6, 7, 8)

# What the last resorts cost a plan, set against judging_penalty: a group
# split around the break (allowed, but not preferred), a competitor in two
# overlapping flights, and, more again, when their warm-ups overlap too.
ACROSS_BREAK = 30
TWO_PLACES = 1000
WARMUPS_OVERLAP = 300

# Ways of placing a group that clashes with another flight, in the order
# tried: not at all, then (the last resort) sharing a competitor with their
# warm-ups apart, then with them overlapping.
KEEP_APART, WARMUPS_APART, WARMUPS_SHARED = None, "warm-ups apart", "warm-ups shared"
FIRST, LAST = "first", "last"

# Disciplines that ideally don't run at the same time, each with the other.
SEPARATE_DISCIPLINES = {"TRI": "TRS", "TRS": "TRI"}


@dataclass(frozen=True)
class Panel:
    kind: str
    number: int
    ultimate: bool = False

    @property
    def name(self):
        return f"{self.kind} {self.number}" + (" (Ultimate)" if self.ultimate else "")


@dataclass
class ScheduledFlight:
    """One flight on the timetable. Times are minutes after midnight."""

    group: object  # FlightGroup
    number: int    # 1 for the group's first flight
    panel: Panel
    warmup_start: int
    start: int     # Competing starts.
    end: int
    # Entry IDs fixed first and last in the competing order, for a competitor
    # in two overlapping flights.
    first_entry: int | None = None
    last_entry: int | None = None

    @property
    def entries(self):
        return self.group.flights[self.number - 1]

    @property
    def minutes_per_competitor(self):
        return (self.end - self.start) / len(self.entries)


@dataclass
class DayPlan:
    day: object  # DaySettings
    groups: list
    flights: list = field(default_factory=list)
    break_start: int | None = None
    stretch: float = 1.0
    trampolines_used: int = 0
    unplaced: list = field(default_factory=list)  # Groups that didn't fit.
    unused_trampolines: list = field(default_factory=list)  # Kept free, e.g. for free bouncing.
    below_preferred: bool = False  # Only less than the preferred time per competitor fits.
    walkout_start: int | None = None  # The Elite Walkout, straight after the break.

    @property
    def last_end(self):
        return max((f.end for f in self.flights), default=None)


@dataclass
class Timetable:
    settings: Settings
    days: list  # DayPlan
    notes: list = field(default_factory=list)  # (issue, detail)

    @property
    def unplaced(self):
        return [group for day in self.days for group in day.unplaced]


def clock(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def ceil5(minutes):
    return int(math.ceil(minutes / 5 - 1e-9)) * 5


def group_level(group):
    """The level used for the Ultimates, ordering and extra time: the class level, or the judge level."""
    return group.level if group.level is not None else group.judge_level


def is_elite(group):
    """Individual trampoline at Elite or Elite-Pro: the groups in the Elite Walkout."""
    return group.discipline == "TRI" and group.level is not None and group.level >= ELITE


def has_walkout(day, groups, settings):
    """Whether a day's plan should hold the Elite Walkout: it has elites and a break."""
    return (day.has_break and settings.timings.elite_walkout_minutes > 0
            and any(is_elite(g) for g in groups))


def warmup_minutes(group, settings):
    """
    A flight's warm-up. Elite and Elite-Pro get ELITE_EXTRA_WARMUP more than
    the others, up to LONGEST_ELITE_WARMUP: 10 minutes becomes 15, and 15
    becomes 20.
    """
    minutes = settings.flights.warmup_minutes
    if is_elite(group):
        return max(minutes, min(minutes + ELITE_EXTRA_WARMUP, LONGEST_ELITE_WARMUP))
    return minutes


def competing_minutes(group, size, stretch, settings):
    """Competing time for a flight of `size` entries, on a 5-minute mark."""
    flights = settings.flights
    minimum = ceil5(size * flights.minutes_per_competitor)
    if stretch <= 1:
        return minimum
    per_competitor = flights.minutes_per_competitor * stretch * (1 + LEVEL_BONUS * (group_level(group) - 1))
    longest = flights.max_flight_minutes - warmup_minutes(group, settings)
    return max(minimum, min(ceil5(size * per_competitor), longest))


def flight_lengths(group, stretch, settings):
    """(warm-up, competing) minutes for each of the group's flights."""
    warmup = warmup_minutes(group, settings)
    return [(warmup, competing_minutes(group, len(flight), stretch, settings)) for flight in group.flights]


def venue_panels(settings):
    venue = settings.venue
    return ([Panel(TRAMPOLINE, n, n in venue.ultimates) for n in range(1, venue.trampolines + 1)]
            + [Panel(DMT, n) for n in range(1, venue.dmt_panels + 1)]
            + [Panel(TUMBLING, n) for n in range(1, venue.tumbling_panels + 1)])


def is_last_day(day, settings):
    """Whether `day` is the last day of the competition, which ends with the medal ceremony."""
    return day == settings.days[-1]


def competing_window(day, settings):
    """
    First and last minute of competing in a day, ignoring the break. Set-down
    comes after the last flight, if the day has one, then on the last day the
    medal ceremony.
    """
    t = settings.timings
    last = is_last_day(day, settings)
    before = setup_minutes(t, day, previous_day(day, settings.days)) + t.general_warmup_minutes
    after = setdown_minutes(t, day, last) + (t.medal_ceremony_minutes if last else 0)
    return minutes_of(day.start) + before, minutes_of(day.end) - after


def sessions(day, settings, break_start, walkout=False):
    """The stretches of the day when flights can run. `walkout` puts the Elite Walkout after the break."""
    first, last = competing_window(day, settings)
    if break_start is None:
        return [(first, last)]
    t = settings.timings
    after = break_start + t.break_minutes + (t.elite_walkout_minutes if walkout else 0)
    return [(first, break_start), (after + t.after_break_warmup_minutes, last)]


def elite_sessions(day, settings, break_start):
    """When elite groups run on a day with the walkout: from the end of the walkout, so the first warms up then."""
    _, last = competing_window(day, settings)
    t = settings.timings
    return [(break_start + t.break_minutes + t.elite_walkout_minutes, last)]


def afternoon_start(plan, settings):
    """When panels start running again after the break: the first flight warm-up after it, at the latest."""
    t = settings.timings
    after = plan.break_start + t.break_minutes
    if plan.walkout_start is not None:
        after += t.elite_walkout_minutes
    return min([after + t.after_break_warmup_minutes]
               + [f.warmup_start for f in plan.flights if f.warmup_start >= plan.break_start])


def break_options(day, settings):
    """Possible break starts, closest to the middle of the allowed window first. [None] for no break."""
    if not day.has_break:
        return [None]
    if day.break_start:
        return [minutes_of(day.break_start)]
    t = settings.timings
    first, last = competing_window(day, settings)
    earliest, latest = minutes_of(t.break_earliest), minutes_of(t.break_latest)
    options = [b for b in range(earliest, latest + 5, 5)
               if first < b and b + t.break_minutes + t.after_break_warmup_minutes < last]
    middle = (earliest + latest) / 2
    return sorted(options, key=lambda b: (abs(b - middle), b)) or [None]


def _order(group):
    return (group_level(group), -group.entry_count, group.name)


def placing_order(groups, seed=None):
    """Groups in the order they are placed: lowest level first, loosened by `seed`."""
    if seed is None:
        return sorted(groups, key=_order)
    rng = random.Random(seed)
    jitter = {id(g): rng.uniform(0, 2) for g in sorted(groups, key=_order)}
    return sorted(groups, key=lambda g: (group_level(g) + jitter[id(g)], _order(g)))


def _penalty(group, panel, panels, elite_day):
    """
    Minutes added to a start time to steer levels to the right trampolines.

    On a day with Elite or Elite-Pro, lower levels keep off the Ultimates more
    strongly, so they are free when the top levels need them.
    """
    if panel.kind != TRAMPOLINE or not any(p.ultimate for p in panels):
        return 0
    level = group_level(group)
    if level >= ELITE and not panel.ultimate:
        return 120
    if level == ADVANCED and not panel.ultimate:
        return 20
    if level < ADVANCED and panel.ultimate and any(not p.ultimate and p.kind == TRAMPOLINE for p in panels):
        return 60 if elite_day else 15
    return 0


def _intervals(start, lengths):
    """(warm-up start, competing start, end) for each flight starting at `start`."""
    result = []
    for warmup, competing in lengths:
        result.append((start, start + warmup, start + warmup + competing))
        start += warmup + competing
    return result


def _clashes(group, intervals, busy):
    for flight, (warmup_start, _, end) in zip(group.flights, intervals):
        for entry in flight:
            for key in entry.person_keys:
                if any(warmup_start < e and s < end for s, e, _, _ in busy.get(key, ())):
                    return True
    return False


def routines(start, end, size, position):
    """
    (start, end) of a competitor's two routines in a flight competing from
    `start` to `end`, at `position` (0 for first) of `size`. Everyone does
    their first routine in order, then their second.
    """
    turn = (end - start) / (2 * size)
    half = (end - start) / 2
    return [(start + position * turn, start + (position + 1) * turn),
            (start + half + position * turn, start + half + (position + 1) * turn)]


def _overlap(a, b):
    return a[0] < b[1] and b[0] < a[1]


def two_places_check(a, a_size, a_position, b, b_size, b_position):
    """
    (routines apart, warm-ups apart) for a competitor in two overlapping
    flights, each (warm-up start, competing start, end). Warm-ups are apart
    when the two warm-ups don't overlap and neither overlaps the competitor's
    routines in the other flight.
    """
    a_routines = routines(a[1], a[2], a_size, a_position)
    b_routines = routines(b[1], b[2], b_size, b_position)
    apart = not any(_overlap(x, y) for x in a_routines for y in b_routines)
    a_warmup, b_warmup = (a[0], a[1]), (b[0], b[1])
    warmups = (not _overlap(a_warmup, b_warmup) and not any(_overlap(a_warmup, r) for r in b_routines)
               and not any(_overlap(b_warmup, r) for r in a_routines))
    return apart, warmups


def _pin_free(pins, side, entry_id, size):
    """Whether `entry_id` can be fixed at `side` of a flight already fixed as `pins` {FIRST: id, LAST: id}."""
    other = LAST if side == FIRST else FIRST
    if pins.get(side) not in (None, entry_id):
        return False
    if size == 1:
        return pins.get(other) in (None, entry_id)
    return pins.get(other) != entry_id


def _two_places(group, intervals, busy, mode):
    """
    For the last resort: the pins that let the group run at `intervals`
    although some of its competitors are already busy, or None.

    Each such competitor may be in only one other overlapping flight. They go
    first in one flight and last in the other, and their routines must not
    overlap. With WARMUPS_APART their warm-ups must be apart too.
    Returns (pins for each of the group's flights, [(other flight, its pins)]).
    """
    new_pins = [{} for _ in group.flights]
    old_pins = {}  # id(ScheduledFlight) -> (flight, {FIRST: id, LAST: id})

    def pins_of(flight):
        if id(flight) not in old_pins:
            old_pins[id(flight)] = (flight, {FIRST: flight.first_entry, LAST: flight.last_entry})
        return old_pins[id(flight)][1]

    for number, (flight, times) in enumerate(zip(group.flights, intervals)):
        for entry in flight:
            for key in entry.person_keys:
                others = [(other, other_entry) for s, e, other, other_entry in busy.get(key, ())
                          if times[0] < e and s < times[2]]
                if not others:
                    continue
                if len(others) > 1:
                    return None
                other, other_entry = others[0]
                other_times = (other.warmup_start, other.start, other.end)
                other_size = len(other.entries)
                for side, other_side in ((FIRST, LAST), (LAST, FIRST)):
                    if not (_pin_free(new_pins[number], side, entry.entry_id, len(flight))
                            and _pin_free(pins_of(other), other_side, other_entry, other_size)):
                        continue
                    position = 0 if side == FIRST else len(flight) - 1
                    other_position = 0 if other_side == FIRST else other_size - 1
                    apart, warmups = two_places_check(times, len(flight), position,
                                                      other_times, other_size, other_position)
                    if apart and (warmups or mode == WARMUPS_SHARED):
                        new_pins[number][side] = entry.entry_id
                        pins_of(other)[other_side] = other_entry
                        break
                else:
                    return None
    return new_pins, list(old_pins.values())


def _fits(group, intervals, busy, staffed, mode):
    """None if the group can't run at `intervals`, otherwise its pins, as from _two_places."""
    if staffed and not staffed(group, intervals):
        return None
    if not _clashes(group, intervals, busy):
        return [{} for _ in group.flights], []
    if mode is KEEP_APART:
        return None
    return _two_places(group, intervals, busy, mode)


def _in_the_way(taken, segments):
    """The latest end of anything in `taken` overlapping `segments`, or None if the panel is free then."""
    ends = [end for start, end in taken for a, b in segments if a < end and start < b]
    return max(ends) if ends else None


def _segments(intervals):
    """The (start, end) stretches a panel is in use for, joining flights that run back to back."""
    segments = []
    for warmup_start, _, end in intervals:
        if segments and segments[-1][1] == warmup_start:
            segments[-1] = (segments[-1][0], end)
        else:
            segments.append((warmup_start, end))
    return segments


def _earliest_start(taken, lengths, group, day_sessions, busy, staffed=None, mode=KEEP_APART):
    """
    The earliest (intervals, pins) for a group's flights back to back on a
    panel already `taken` at some times, or None. `staffed`, if given, says
    whether the group's panel can be staffed at those times.
    """
    total = sum(w + c for w, c in lengths)
    for session_start, session_end in day_sessions:
        t = session_start
        while t + total <= session_end:
            blocked = _in_the_way(taken, [(t, t + total)])
            if blocked is not None:
                t = blocked
                continue
            intervals = _intervals(t, lengths)
            pins = _fits(group, intervals, busy, staffed, mode)
            if pins is None:
                t += 5
            else:
                return intervals, pins
    return None


def _split_start(taken, lengths, group, day_sessions, busy, staffed=None, mode=KEEP_APART):
    """
    A group's flights split around the break, as (intervals, pins), or None.
    The first flights run before the break, ending as near it as they can, and
    the rest go first on the same panel after it. A single flight is never
    split, and as many flights as possible go before the break.
    """
    if len(day_sessions) != 2 or len(lengths) < 2:
        return None
    (morning_start, morning_end), (afternoon_start, afternoon_end) = day_sessions
    for before in range(len(lengths) - 1, 0, -1):
        morning, afternoon = lengths[:before], lengths[before:]
        later = _intervals(afternoon_start, afternoon)
        if later[-1][2] > afternoon_end or _in_the_way(taken, _segments(later)) is not None:
            continue
        t = morning_end - sum(w + c for w, c in morning)
        while t >= morning_start:
            intervals = _intervals(t, morning) + later
            if _in_the_way(taken, _segments(intervals)) is None:
                pins = _fits(group, intervals, busy, staffed, mode)
                if pins is not None:
                    return intervals, pins
            t -= 5
    return None


def _best_panel(group, lengths, panels, day_sessions, taken, busy, elite_day, staffed=None,
                mode=KEEP_APART, split=False):
    """(panel, intervals, pins) where the group can start soonest, steered by _penalty, or None."""
    find = _split_start if split else _earliest_start
    best = None
    for panel in panels:
        if panel.kind != PANEL_KIND.get(group.discipline):
            continue
        found = find(taken[panel], lengths, group, day_sessions, busy, staffed, mode)
        if found is None:
            continue
        intervals, pins = found
        score = (intervals[0][0] + _penalty(group, panel, panels, elite_day), panel.number)
        if best is None or score < best[0]:
            best = (score, panel, intervals, pins)
    return None if best is None else best[1:]


def place(groups, panels, day_sessions, stretch, settings, seed=None, walkout_sessions=None, staffing=None,
          split=False, two_places=False, synchro_apart=False):
    """
    Place every group on a panel. Returns (flights, unplaced groups).

    With `walkout_sessions` (a day with the Elite Walkout), elite groups are
    placed first, from the end of the walkout, so the first warms up straight
    after it. An elite group that can't fit then goes wherever it can. Every
    other group follows, in placing_order, as early as it can.

    With `staffing` (judging.Staffing), a group only starts once the judges
    free then can staff its panel too. If it can't be staffed anywhere, it
    goes wherever it fits, and fill_day reports what's short.

    A group that can't fit otherwise may, with `split`, have its flights split
    around the break. With `two_places` (the last resort), it may then share
    competitors with an overlapping flight, keeping their warm-ups apart if it
    can.

    With `synchro_apart`, synchro and individual trampoline groups first look
    for a time when the other isn't running, and only then go alongside it.
    """
    tracker = staffing.tracker() if staffing else None
    staffed = tracker.fits if tracker else None
    taken = {panel: [] for panel in panels}
    busy = {}  # person key -> [(warm-up start, end, ScheduledFlight, entry ID)]
    flights, unplaced = [], []
    if walkout_sessions:
        elites = sorted((g for g in groups if is_elite(g)), key=_order)
        order = ([(g, walkout_sessions) for g in elites]
                 + [(g, day_sessions) for g in placing_order([g for g in groups if not is_elite(g)], seed)])
        elite_day = False  # The elites already have their trampolines.
    else:
        order = [(g, day_sessions) for g in placing_order(groups, seed)]
        elite_day = any(group_level(g) >= ELITE for g in groups if PANEL_KIND.get(g.discipline) == TRAMPOLINE)
    modes = [KEEP_APART] + ([WARMUPS_APART, WARMUPS_SHARED] if two_places else [])
    placed = {discipline: [] for discipline in SEPARATE_DISCIPLINES}  # discipline -> [(start, end)]

    def apart(group, intervals):
        other = placed[SEPARATE_DISCIPLINES[group.discipline]]
        return not any(warmup_start < e and s < end for warmup_start, _, end in intervals for s, e in other)

    def check(staff, keep_apart):
        if not keep_apart:
            return staff
        return lambda g, i: apart(g, i) and (staff is None or staff(g, i))

    for group, group_sessions in order:
        lengths = flight_lengths(group, stretch, settings)
        keep_apart = [True, False] if synchro_apart and group.discipline in SEPARATE_DISCIPLINES else [False]
        # Elites after the walkout even if short of judges, before anywhere else.
        tries = [(s, check(staff, separate), splitting, mode)
                 for mode in modes
                 for s in ([group_sessions] if group_sessions is day_sessions
                           else [group_sessions, day_sessions])
                 for staff in ([staffed, None] if staffed else [None])
                 for separate in keep_apart
                 for splitting in ([False, True] if split else [False])]
        best = None
        for try_sessions, try_staffed, splitting, mode in tries:
            best = _best_panel(group, lengths, panels, try_sessions, taken, busy, elite_day, try_staffed,
                               mode, splitting)
            if best is not None:
                break
        if best is None:
            unplaced.append(group)
            continue
        panel, intervals, (new_pins, changed) = best
        for other, pins in changed:
            other.first_entry, other.last_entry = pins[FIRST], pins[LAST]
        if tracker:
            tracker.add(group, intervals)
        for number, (flight, (warmup_start, competing_start, end), pins) in enumerate(
                zip(group.flights, intervals, new_pins), start=1):
            scheduled = ScheduledFlight(group, number, panel, warmup_start, competing_start, end,
                                        pins.get(FIRST), pins.get(LAST))
            flights.append(scheduled)
            for entry in flight:
                for key in entry.person_keys:
                    busy.setdefault(key, []).append((warmup_start, end, scheduled, entry.entry_id))
        taken[panel] += _segments(intervals)
        if group.discipline in placed:
            placed[group.discipline] += [(warmup_start, end) for warmup_start, _, end in intervals]
    return flights, unplaced


def synchro_alongside(flights):
    """The synchro flights running at the same time as an individual trampoline flight, warm-ups included."""
    individual = [f for f in flights if f.group.discipline == "TRI"]
    return [f for f in flights if f.group.discipline == "TRS"
            and any(f.warmup_start < o.end and o.warmup_start < f.end for o in individual)]


def synchro_cost(flights):
    """What synchro running alongside individual trampoline costs a plan."""
    return SYNCHRO_ALONGSIDE * len(synchro_alongside(flights))


def across_break(flights):
    """{group: (flights before the break, flights in all)} for each group split around the break."""
    by_group = {}
    for flight in flights:
        by_group.setdefault(id(flight.group), []).append(flight)
    split = {}
    for mine in by_group.values():
        mine.sort(key=lambda f: f.number)
        for before, (a, b) in enumerate(zip(mine, mine[1:]), start=1):
            if b.warmup_start > a.end:
                split[mine[0].group.name] = (before, len(mine))
                break
    return split


def _position(flight, entry_id):
    if flight.first_entry == entry_id:
        return 0
    if flight.last_entry == entry_id:
        return len(flight.entries) - 1
    return None


def two_places(flights):
    """
    Every competitor in two overlapping flights, as (name, the flight they go
    first in, the flight they go last in, warm-ups apart).
    """
    by_person, names = {}, {}
    for flight in flights:
        for entry in flight.entries:
            same_length = len(entry.names) == len(entry.person_keys)
            for index, key in enumerate(entry.person_keys):
                by_person.setdefault(key, []).append((flight, entry))
                names[key] = entry.names[index] if same_length else entry.name
    found = []
    for key, mine in by_person.items():
        for i, (a, a_entry) in enumerate(mine):
            for b, b_entry in mine[i + 1:]:
                # Two entries in one merged flight, such as a synchro gymnast
                # with two partners, aren't two places.
                if a is b or not (a.warmup_start < b.end and b.warmup_start < a.end):
                    continue
                if _position(a, a_entry.entry_id) != 0:
                    a, b = b, a
                _, warmups = two_places_check(
                    (a.warmup_start, a.start, a.end), len(a.entries), 0,
                    (b.warmup_start, b.start, b.end), len(b.entries), len(b.entries) - 1)
                found.append((names[key], a, b, warmups))
    return found


def last_resort_cost(flights):
    """What a plan's last resorts cost: groups across the break, and competitors in two places."""
    cost = ACROSS_BREAK * len(across_break(flights))
    for *_, warmups in two_places(flights):
        cost += TWO_PLACES + (0 if warmups else WARMUPS_OVERLAP)
    return cost


def apply_competing_order(flights):
    """Put every entry fixed first or last in a flight there, keeping the others in their order."""
    for flight in flights:
        entries = flight.group.flights[flight.number - 1]
        if flight.first_entry is not None:
            entries.sort(key=lambda e: e.entry_id != flight.first_entry)
        if flight.last_entry is not None:
            entries.sort(key=lambda e: e.entry_id == flight.last_entry)


def quality(flights, break_start, walkout, day, groups, rate, settings):
    """
    How well a timetable that fits works, lower being better: its judging (if
    `rate` is given), how well the elites are kept on their own (elite_cost),
    the last resorts used (last_resort_cost), and synchro alongside
    individual trampoline (synchro_cost).
    """
    score = elite_cost(flights) + last_resort_cost(flights) + synchro_cost(flights)
    if rate is not None:
        candidate = DayPlan(day, groups, flights=flights, break_start=break_start)
        _settle_break(candidate, walkout, settings)
        score += rate(candidate)
    return score


def _best_fit(fits, day, groups, rate, settings):
    """
    The best of the timetables that fit, each (cost, break start, walkout,
    flights, how it was made), with its quality: (quality, fit).

    By plan_cost, or, if `rate` is given, the best JUDGED_CANDIDATES by
    plan_cost are compared on quality first, then plan_cost.
    """
    fits = sorted(fits, key=lambda f: f[0])
    if rate is None:
        best = fits[0]
        return quality(best[3], best[1], best[2], day, groups, None, settings), best
    rated = [(quality(fit[3], fit[1], fit[2], day, groups, rate, settings), fit)
             for fit in fits[:JUDGED_CANDIDATES]]
    return min(rated, key=lambda r: (r[0], r[1][0]))


def trampoline_counts(settings):
    """The numbers of trampolines to try, best first, from [venue] trampolines_to_use."""
    venue = settings.venue
    total = venue.trampolines
    if venue.trampolines_to_use == FEWEST_TRAMPOLINES:
        return list(range(1, total + 1))
    if venue.trampolines_to_use == ALL_TRAMPOLINES:
        if venue.free_bouncing and total >= FREE_BOUNCING_FROM:
            return [total - 1, total]
        return [total]
    return [venue.trampolines_to_use]


def elite_cost(flights):
    """
    How far a plan is from the elites competing on their own at the end of the day.

    Each other flight running alongside the elite flights costs
    ALONGSIDE_ELITES, and each still running after the last elite flight
    costs AFTER_ELITES.
    """
    elite = [f for f in flights if is_elite(f.group)]
    if not elite:
        return 0
    first, last = min(f.warmup_start for f in elite), max(f.end for f in elite)
    cost = 0
    for flight in flights:
        if is_elite(flight.group):
            continue
        if flight.end > last:
            cost += AFTER_ELITES
        elif flight.end > first:
            cost += ALONGSIDE_ELITES
    return cost


def plan_cost(flights, break_start, panels, breaks):
    """
    How good a plan is, lower being better, in minutes.

    The finishing time, plus a little for the average flight's finishing
    time, so the earlier everything is done the better. Every Elite or
    Elite-Pro group off an Ultimate costs an hour and every Advanced group 15
    minutes, while there is an Ultimate. A break away from the middle of the
    allowed times costs a little, elites not on their own cost elite_cost,
    the last resorts cost last_resort_cost, and synchro alongside individual
    trampoline costs synchro_cost.
    """
    cost = max(f.end for f in flights) + EARLY_WEIGHT * sum(f.end for f in flights) / len(flights)
    cost += elite_cost(flights) + last_resort_cost(flights) + synchro_cost(flights)
    if any(p.ultimate for p in panels):
        for flight in flights:
            if flight.panel.kind == TRAMPOLINE and not flight.panel.ultimate and flight.number == 1:
                level = group_level(flight.group)
                cost += 60 if level >= ELITE else 15 if level == ADVANCED else 0
    if break_start is not None and breaks and breaks[0] is not None:
        cost += abs(break_start - breaks[0]) / 10  # breaks[0] is the closest to the middle.
    return cost


def _trampolines(panels, count):
    """`count` trampolines, Ultimates first, in number order."""
    trampolines = sorted((p for p in panels if p.kind == TRAMPOLINE), key=lambda p: (not p.ultimate, p.number))
    return sorted(trampolines[:count], key=lambda p: p.number)


def plan_day(day, groups, settings, rate=None, staffing=None):
    """
    The best plan for one day's groups, following the goal in [judging].

    `rate`, if given, scores a DayPlan's judging (lower is better). The best
    JUDGED_CANDIDATES timetables that fit are then compared on judging first.
    `staffing`, if given, makes a day's judging.Staffing, so flights only go
    as early as the judges allow.
    """
    plan = DayPlan(day, groups)
    if not groups:
        return plan
    panels = venue_panels(settings)
    others = [p for p in panels if p.kind != TRAMPOLINE]
    trampolines = sum(1 for p in panels if p.kind == TRAMPOLINE)
    needs_trampolines = any(PANEL_KIND.get(g.discipline) == TRAMPOLINE for g in groups)
    fewest = settings.judging.goal == FEWEST_JUDGES

    counts = trampoline_counts(settings) if needs_trampolines else [trampolines]
    breaks = break_options(day, settings)
    walkout = has_walkout(day, groups, settings)
    staff = staffing(day) if staffing else None
    if fewest:
        # The preferred time first, then, only if nothing fits, less.
        preferred = settings.flights.preferred_minutes_per_competitor / settings.flights.minutes_per_competitor
        passes = [[preferred], sorted((s for s in STRETCHES if s < preferred), reverse=True)]
    else:
        passes = [[1.0]]

    def attempt(chosen, stretch, seed, break_start, split, two, apart=False):
        on = walkout and break_start is not None
        return place(groups, chosen, sessions(day, settings, break_start, on), stretch, settings, seed,
                     elite_sessions(day, settings, break_start) if on else None, staff, split, two,
                     apart), on

    # Each pass of stretches is tried without, then with, groups split around
    # the break. Only when nothing fits does the last resort, competitors in
    # two places at once, come in, from the preferred time down again. With
    # both synchro and individual trampoline on the day, plans keeping them
    # apart are made too, and the best of either kind is kept.
    steps = [(pass_stretches, False) for pass_stretches in passes]
    steps.append(([s for pass_stretches in passes for s in pass_stretches], True))
    splits = [False, True] if any(b is not None for b in breaks) else [False]
    disciplines = {g.discipline for g in groups}
    aparts = [False, True] if set(SEPARATE_DISCIPLINES) <= disciplines else [False]
    for pass_stretches, two in steps:
        for count in counts:
            chosen = _trampolines(panels, count) + others
            for stretch in pass_stretches:
                for split in splits:
                    fits = []
                    for seed in ORDER_SEEDS:
                        for break_start in breaks:
                            for apart in aparts:
                                (flights, unplaced), on = attempt(chosen, stretch, seed, break_start, split, two,
                                                                  apart)
                                if not unplaced:
                                    cost = plan_cost(flights, break_start, chosen, breaks)
                                    fits.append((cost, break_start, on, flights, (seed, split, two, apart)))
                    if fits:
                        score, (_, break_start, on, flights, how) = _best_fit(fits, day, groups, rate, settings)
                        if fewest and pass_stretches is passes[0] and is_last_day(day, settings):
                            more = _stretch_last_day(attempt, chosen, stretch, how, break_start, score,
                                                     day, groups, rate, settings)
                            if more is not None:
                                stretch, flights, on = more
                        plan.flights, plan.break_start, plan.stretch = flights, break_start, stretch
                        plan.trampolines_used = count if needs_trampolines else 0
                        plan.unused_trampolines = [p for p in panels if p.kind == TRAMPOLINE and p not in chosen]
                        plan.below_preferred = fewest and stretch < passes[0][0]
                        _settle_break(plan, on, settings)
                        apply_competing_order(plan.flights)
                        return plan

    # Nothing fits: use every panel and the minimum time, and report what's left over.
    best = None
    for seed in ORDER_SEEDS:
        for break_start in breaks:
            (flights, unplaced), on = attempt(panels, 1.0, seed, break_start, True, True)
            key = (len(unplaced), last_resort_cost(flights), max((f.end for f in flights), default=0))
            if best is None or key < best[0]:
                best = (key, break_start, on, flights, unplaced)
    _, plan.break_start, on, plan.flights, plan.unplaced = best
    plan.trampolines_used = trampolines if needs_trampolines else 0
    plan.below_preferred = fewest
    _settle_break(plan, on, settings)
    apply_competing_order(plan.flights)
    return plan


def _stretch_last_day(attempt, chosen, stretch, how, break_start, score, day, groups, rate, settings):
    """
    On the last day, give flights more time than the preferred time if the
    day has room: (stretch, flights, walkout) for the most time that still
    fits, or None. It must work at least as well as the plan at the
    preferred time: no worse judging, elites, last resorts or synchro. The
    same order, break and panels are kept, so it's quick to try.
    """
    per_competitor = settings.flights.minutes_per_competitor
    most = MOST_STRETCH * per_competitor
    minutes = stretch * per_competitor + STRETCH_STEP_MINUTES
    longer = []
    while minutes <= most + 1e-9:
        longer.append(minutes / per_competitor)
        minutes += STRETCH_STEP_MINUTES
    seed, split, two, apart = how
    for more in reversed(longer):
        (flights, unplaced), on = attempt(chosen, more, seed, break_start, split, two, apart)
        if unplaced:
            continue
        if quality(flights, break_start, on, day, groups, rate, settings) <= score + 1e-9:
            return more, flights, on
    return None


def _settle_break(plan, walkout, settings):
    """
    A day whose flights all finish before the break has no break. The Elite
    Walkout, if the plan was made with it, goes straight after the break, as
    long as an elite group competes after it.
    """
    if plan.break_start is not None and all(f.end <= plan.break_start for f in plan.flights):
        plan.break_start = None
    plan.walkout_start = None
    if walkout and plan.break_start is not None and any(
            is_elite(f.group) and f.warmup_start >= plan.break_start for f in plan.flights):
        plan.walkout_start = plan.break_start + settings.timings.break_minutes


def base_minutes(group, settings):
    """A group's minutes with the minimum competing time, warm-ups included."""
    return sum(w + c for w, c in flight_lengths(group, 1.0, settings))


def day_capacity(day, settings, kind):
    """Rough minutes of competing a day has for one kind of panel, across all its panels."""
    first, last = competing_window(day, settings)
    minutes = last - first
    if day.has_break:
        minutes -= settings.timings.break_minutes + settings.timings.after_break_warmup_minutes
    count = sum(1 for p in venue_panels(settings) if p.kind == kind)
    return max(minutes, 0) * count


def assign_days(groups, settings):
    """
    Choose each flight group's day: {day name: [groups]}.

    - A group with a class fixed to a day goes on that day.
    - One day: everything.
    - Two days: trampoline on the first day and synchro on the second. DMT
      and tumbling go where there is most room.
    - Three or more days: Elite and Elite-Pro on the second day. Everything
      else, lowest levels first, fills the days in order.
    - A group that doesn't fit its preferred day goes to the next, or to the
      day with the most room left.
    The room is a rough estimate. Anything that doesn't fit on the day is
    reported when the day is planned.
    """
    days = list(settings.days)
    by_day = {day.name: [] for day in days}
    if len(days) == 1:
        by_day[days[0].name] = list(groups)
        return by_day

    room = {(day.name, kind): day_capacity(day, settings, kind) for day in days
            for kind in (TRAMPOLINE, DMT, TUMBLING)}

    def put(group, day_name):
        by_day[day_name].append(group)
        room[(day_name, PANEL_KIND.get(group.discipline, TRAMPOLINE))] -= base_minutes(group, settings)

    for group in groups:
        if group.day in by_day:
            put(group, group.day)

    for group in sorted((g for g in groups if g.day not in by_day), key=_order):
        kind = PANEL_KIND.get(group.discipline, TRAMPOLINE)
        names = [day.name for day in days]
        if len(days) == 2:
            if group.discipline == "TRI":
                preferred = names
            elif group.discipline == "TRS":
                preferred = names[::-1]
            else:
                preferred = sorted(names, key=lambda n: -room[(n, kind)])
        elif group_level(group) >= ELITE:
            preferred = [names[1]] + names[2:] + names[:1]
        else:
            preferred = names
        need = base_minutes(group, settings)
        day_name = next((n for n in preferred if room[(n, kind)] >= need),
                        max(preferred, key=lambda n: room[(n, kind)]))
        put(group, day_name)
    return by_day


def build_timetable(groups, settings=None, rate=None, staffing=None):
    """Plan every day of the competition. `rate` scores a day's judging, as in plan_day."""
    settings = settings or Settings()
    by_day = assign_days(groups, settings)
    timetable = Timetable(settings, [plan_day(day, by_day[day.name], settings, rate, staffing)
                                     for day in settings.days])
    for plan in timetable.days:
        for group in plan.unplaced:
            timetable.notes.append(("Didn't fit", f"{plan.day.name}: {group.name} could not be placed. "
                                                  "Add a panel, lengthen the day, or move a class to another day"))
        if plan.flights and plan.below_preferred and not plan.unplaced:
            minutes = settings.flights.minutes_per_competitor * plan.stretch
            timetable.notes.append(("Tight day", f"{plan.day.name} only fits with about {minutes:g} minutes "
                                                 f"per competitor, less than the preferred "
                                                 f"{settings.flights.preferred_minutes_per_competitor:g}"))
        timetable.notes += _elite_notes(plan, settings)
        timetable.notes += _last_resort_notes(plan)
        timetable.notes += _synchro_notes(plan)
        venue = settings.venue
        if (plan.flights and venue.trampolines_to_use == ALL_TRAMPOLINES and venue.free_bouncing
                and venue.trampolines >= FREE_BOUNCING_FROM and not plan.unused_trampolines
                and any(f.panel.kind == TRAMPOLINE for f in plan.flights)):
            timetable.notes.append(("No free bouncing", f"{plan.day.name} needs every trampoline, so none is "
                                                        "kept free for free bouncing"))
    return timetable


def day_wide_events(plan, settings):
    """(start, end, activity) for the activities across every panel, in time order."""
    t = settings.timings
    day_start = minutes_of(plan.day.start)
    first, _ = competing_window(plan.day, settings)
    # A day with no set-up, because it was done the day before or the
    # trampolines stayed up overnight, starts with the general warm-up.
    setup = setup_minutes(t, plan.day, previous_day(plan.day, settings.days))
    events = [(day_start, day_start + setup, "Set-up"),
              (day_start + setup, first, "General warm-up")]
    if plan.break_start is not None:
        after = plan.break_start + t.break_minutes
        events.append((plan.break_start, after, "Break"))
        if plan.walkout_start is not None:
            events.append((after, after + t.elite_walkout_minutes, "Elite Walkout"))
            after += t.elite_walkout_minutes
        events.append((after, after + t.after_break_warmup_minutes, "Warm-up after break"))
    end = plan.last_end or first
    if is_last_day(plan.day, settings) and ceremony_at_day_end(settings) and plan.flights:
        # The ceremony ends when the day does. Time left after the last flight
        # is free bouncing, before set-down.
        setdown = minutes_of(plan.day.end) - t.medal_ceremony_minutes - t.setdown_minutes
        events.append((end, setdown, "Free bouncing"))
        end = setdown
    # Earlier days only have set-down if the organisers say so.
    setdown = setdown_minutes(t, plan.day, is_last_day(plan.day, settings))
    events.append((end, end + setdown, "Set-down"))
    if is_last_day(plan.day, settings):
        end += setdown
        events.append((end, end + t.medal_ceremony_minutes, "Medal ceremony"))
    return [(s, e, a) for s, e, a in events if e > s]


def ceremony_at_day_end(settings):
    """
    Whether the medal ceremony ends at the last day's end time. It does with
    "fewest judges". With "finish earliest" it follows set-down straight away,
    so everyone can go home sooner.
    """
    return settings.judging.goal == FEWEST_JUDGES


def _flight_name(flight):
    return (f"{flight.group.name} flight {flight.number} ({flight.panel.name}, "
            f"{clock(flight.start)}-{clock(flight.end)})")


def _synchro_notes(plan):
    """(issue, detail) when synchro runs at the same time as individual trampoline."""
    alongside = sorted({f.group.name for f in synchro_alongside(plan.flights)})
    if not alongside:
        return []
    return [("Synchro alongside individual", f"{plan.day.name}: {', '.join(alongside)} run at the same time as "
                                             "individual trampoline, as keeping them apart worked less well "
                                             "for the judges, the elites or the length of the day")]


def _last_resort_notes(plan):
    """(issue, detail) for each group split around the break and each competitor in two places."""
    day = plan.day.name
    notes = []
    for name, (before, total) in across_break(plan.flights).items():
        flights = "flight 1" if before == 1 else f"flights 1 to {before}"
        after = f"flight {total}" if before + 1 == total else f"flights {before + 1} to {total}"
        notes.append(("Class across the break", f"{day}: {name} has {flights} before the break and {after} "
                                                "after it, on the same panel with the same judges"))
    for name, first, last, warmups in two_places(plan.flights):
        notes.append(("Competitor in two places", f"{day}: {name} competes first in {_flight_name(first)} and "
                                                  f"last in {_flight_name(last)}, which overlap. It's the only "
                                                  "way the day fits"))
        if not warmups:
            notes.append(("Warm-ups overlap", f"{day}: {name} can't be at both warm-ups in full, for "
                                              f"{first.group.name} flight {first.number} and {last.group.name} "
                                              f"flight {last.number}"))
    return notes


def _elite_notes(plan, settings):
    """(issue, detail) for a day where the elites aren't after the walkout, or not on their own."""
    elite = [f for f in plan.flights if is_elite(f.group)]
    if not elite or settings.timings.elite_walkout_minutes == 0:
        return []
    day = plan.day.name
    if plan.walkout_start is None:
        if plan.break_start is None:
            return [("No Elite Walkout", f"{day} has no break, so the Elite Walkout isn't on the timetable")]
        return [("No Elite Walkout", f"{day}: the elites don't all fit after the break, so the Elite Walkout "
                                     "isn't on the timetable")]
    notes = []
    before = sorted({f.group.name for f in elite if f.warmup_start < plan.walkout_start})
    if before:
        notes.append(("Elites before the walkout", f"{day}: {', '.join(before)} only fit before the break"))
    first, last = min(f.warmup_start for f in elite), max(f.end for f in elite)
    others = [f for f in plan.flights if not is_elite(f.group) and f.end > first]
    after = sorted({f.group.name for f in others if f.end > last})
    alongside = sorted({f.group.name for f in others} - set(after))
    if alongside:
        notes.append(("Elites not on their own", f"{day}: {', '.join(alongside)} run at the same time as the "
                                                 "elites, as there isn't room for them before the break"))
    if after:
        notes.append(("Classes after the elites", f"{day}: {', '.join(after)} finish after the elites, as "
                                                  "there isn't room for them sooner"))
    return notes


def timetable_rows(timetable):
    """One row per activity, for 11_Timetable.csv, in day and time order."""
    rows = []

    def add(plan, start, end, panel, activity, flight=None):
        rows.append({
            "Day": plan.day.name,
            "Start": clock(start),
            "End": clock(end),
            "Panel": panel,
            "Activity": activity,
            "Flight Group": flight.group.name if flight else None,
            "Flight": f"{flight.number} of {len(flight.group.flights)}" if flight else None,
            "Competitors": len(flight.entries) if flight else None,
            "Minutes per Competitor": round(flight.minutes_per_competitor, 1) if flight and activity == "Competing" else None,
            "_order": (timetable.settings.day_names.index(plan.day.name), start, panel),
        })

    for plan in timetable.days:
        first, _ = competing_window(plan.day, timetable.settings)
        for start, end, activity in day_wide_events(plan, timetable.settings):
            # The first elite flight warms up during the warm-up after the break.
            busy = any(f.warmup_start < end and start < f.end for f in plan.flights)
            add(plan, start, end, "All other panels" if busy else "All panels", activity)
        for flight in plan.flights:
            add(plan, flight.warmup_start, flight.start, flight.panel.name, "Warm-up", flight)
            add(plan, flight.start, flight.end, flight.panel.name, "Competing", flight)
        end = plan.last_end or first
        for panel in plan.unused_trampolines:
            if plan.flights:
                add(plan, first, end, panel.name, "Free bouncing")
        for group in plan.unplaced:
            rows.append({"Day": plan.day.name, "Start": None, "End": None, "Panel": None,
                         "Activity": "Not placed", "Flight Group": group.name,
                         "Flight": None, "Competitors": group.entry_count, "Minutes per Competitor": None,
                         "_order": (timetable.settings.day_names.index(plan.day.name), 10 ** 6, group.name)})

    rows.sort(key=lambda r: r["_order"])
    for row in rows:
        del row["_order"]
    return rows
