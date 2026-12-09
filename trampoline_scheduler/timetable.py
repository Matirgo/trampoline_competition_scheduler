"""
The timetable: which flight group runs on which panel, and when.

Rules (see docs/Scheduling_Rules.md):
- Every time is on a 5-minute mark.
- A flight group's flights run back to back on one panel, so the same judges
  judge all of them. Each flight warms up on its panel straight before it
  competes.
- Nobody competes in two places at once: a competitor's flight, warm-up
  included, never overlaps another of their flights.
- A flight group never runs across the break.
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
    ALL_TRAMPOLINES, FEWEST_JUDGES, FEWEST_TRAMPOLINES, FREE_BOUNCING_FROM, Settings, minutes_of,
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


def competing_minutes(group, size, stretch, settings):
    """Competing time for a flight of `size` entries, on a 5-minute mark."""
    flights = settings.flights
    minimum = ceil5(size * flights.minutes_per_competitor)
    if stretch <= 1:
        return minimum
    per_competitor = flights.minutes_per_competitor * stretch * (1 + LEVEL_BONUS * (group_level(group) - 1))
    longest = flights.max_flight_minutes - flights.warmup_minutes
    return max(minimum, min(ceil5(size * per_competitor), longest))


def flight_lengths(group, stretch, settings):
    """(warm-up, competing) minutes for each of the group's flights."""
    return [(settings.flights.warmup_minutes, competing_minutes(group, len(flight), stretch, settings))
            for flight in group.flights]


def venue_panels(settings):
    venue = settings.venue
    return ([Panel(TRAMPOLINE, n, n in venue.ultimates) for n in range(1, venue.trampolines + 1)]
            + [Panel(DMT, n) for n in range(1, venue.dmt_panels + 1)]
            + [Panel(TUMBLING, n) for n in range(1, venue.tumbling_panels + 1)])


def competing_window(day, settings):
    """First and last minute of competing in a day, ignoring the break."""
    t = settings.timings
    return (minutes_of(day.start) + t.setup_minutes + t.general_warmup_minutes,
            minutes_of(day.end) - t.setdown_minutes)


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
                if any(warmup_start < e and s < end for s, e in busy.get(key, ())):
                    return True
    return False


def _earliest_start(taken, lengths, group, day_sessions, busy, staffed=None):
    """
    The earliest start for a group on a panel already `taken` at some times,
    or None. `staffed`, if given, says whether the group's panel can be
    staffed at those times.
    """
    total = sum(w + c for w, c in lengths)
    for session_start, session_end in day_sessions:
        t = session_start
        while t + total <= session_end:
            in_the_way = [end for start, end in taken if t < end and start < t + total]
            if in_the_way:
                t = max(in_the_way)
                continue
            intervals = _intervals(t, lengths)
            if _clashes(group, intervals, busy) or (staffed and not staffed(group, intervals)):
                t += 5
            else:
                return t
    return None


def _best_panel(group, lengths, panels, day_sessions, taken, busy, elite_day, staffed=None):
    """(panel, start) where the group can start soonest, steered by _penalty, or None."""
    best = None
    for panel in panels:
        if panel.kind != PANEL_KIND.get(group.discipline):
            continue
        start = _earliest_start(taken[panel], lengths, group, day_sessions, busy, staffed)
        if start is None:
            continue
        score = (start + _penalty(group, panel, panels, elite_day), panel.number)
        if best is None or score < best[0]:
            best = (score, panel, start)
    return None if best is None else best[1:]


def place(groups, panels, day_sessions, stretch, settings, seed=None, walkout_sessions=None, staffing=None):
    """
    Place every group on a panel. Returns (flights, unplaced groups).

    With `walkout_sessions` (a day with the Elite Walkout), elite groups are
    placed first, from the end of the walkout, so the first warms up straight
    after it. An elite group that can't fit then goes wherever it can. Every
    other group follows, in placing_order, as early as it can.

    With `staffing` (judging.Staffing), a group only starts once the judges
    free then can staff its panel too. If it can't be staffed anywhere, it
    goes wherever it fits, and fill_day reports what's short.
    """
    tracker = staffing.tracker() if staffing else None
    staffed = tracker.fits if tracker else None
    taken = {panel: [] for panel in panels}
    busy = {}
    flights, unplaced = [], []
    if walkout_sessions:
        elites = sorted((g for g in groups if is_elite(g)), key=_order)
        order = ([(g, walkout_sessions) for g in elites]
                 + [(g, day_sessions) for g in placing_order([g for g in groups if not is_elite(g)], seed)])
        elite_day = False  # The elites already have their trampolines.
    else:
        order = [(g, day_sessions) for g in placing_order(groups, seed)]
        elite_day = any(group_level(g) >= ELITE for g in groups if PANEL_KIND.get(g.discipline) == TRAMPOLINE)
    for group, group_sessions in order:
        lengths = flight_lengths(group, stretch, settings)
        # Elites after the walkout even if short of judges, before anywhere else.
        tries = [(s, check) for s in ([group_sessions] if group_sessions is day_sessions
                                      else [group_sessions, day_sessions])
                 for check in ([staffed, None] if staffed else [None])]
        best = None
        for try_sessions, try_staffed in tries:
            best = _best_panel(group, lengths, panels, try_sessions, taken, busy, elite_day, try_staffed)
            if best is not None:
                break
        if best is None:
            unplaced.append(group)
            continue
        panel, start = best
        intervals = _intervals(start, lengths)
        if tracker:
            tracker.add(group, intervals)
        for number, (flight, (warmup_start, competing_start, end)) in enumerate(
                zip(group.flights, intervals), start=1):
            flights.append(ScheduledFlight(group, number, panel, warmup_start, competing_start, end))
            for entry in flight:
                for key in entry.person_keys:
                    busy.setdefault(key, []).append((warmup_start, end))
        taken[panel].append((intervals[0][0], intervals[-1][2]))
    return flights, unplaced


def _best_fit(fits, day, groups, rate, settings):
    """
    The best of the timetables that fit: (cost, break start, walkout, flights).

    By plan_cost, or, if `rate` is given, by judging and how well the elites
    are kept on their own (elite_cost), then by plan_cost.
    """
    fits = sorted(fits, key=lambda f: f[0])
    if rate is None:
        return fits[0]
    rated = []
    for cost, break_start, walkout, flights in fits[:JUDGED_CANDIDATES]:
        candidate = DayPlan(day, groups, flights=flights, break_start=break_start)
        _settle_break(candidate, walkout, settings)
        rated.append((rate(candidate) + elite_cost(flights), cost, break_start, walkout, flights))
    _, cost, break_start, walkout, flights = min(rated, key=lambda r: (r[0], r[1]))
    return cost, break_start, walkout, flights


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
    allowed times costs a little, and elites not on their own cost elite_cost.
    """
    cost = max(f.end for f in flights) + EARLY_WEIGHT * sum(f.end for f in flights) / len(flights)
    cost += elite_cost(flights)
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

    def attempt(chosen, stretch, seed, break_start):
        on = walkout and break_start is not None
        return place(groups, chosen, sessions(day, settings, break_start, on), stretch, settings, seed,
                     elite_sessions(day, settings, break_start) if on else None, staff), on

    for pass_number, pass_stretches in enumerate(passes):
        for count in counts:
            chosen = _trampolines(panels, count) + others
            for stretch in pass_stretches:
                fits = []
                for seed in ORDER_SEEDS:
                    for break_start in breaks:
                        (flights, unplaced), on = attempt(chosen, stretch, seed, break_start)
                        if not unplaced:
                            cost = plan_cost(flights, break_start, chosen, breaks)
                            fits.append((cost, break_start, on, flights))
                if fits:
                    _, break_start, on, flights = _best_fit(fits, day, groups, rate, settings)
                    plan.flights, plan.break_start, plan.stretch = flights, break_start, stretch
                    plan.trampolines_used = count if needs_trampolines else 0
                    plan.unused_trampolines = [p for p in panels if p.kind == TRAMPOLINE and p not in chosen]
                    plan.below_preferred = fewest and pass_number > 0
                    _settle_break(plan, on, settings)
                    return plan

    # Nothing fits: use every panel and the minimum time, and report what's left over.
    best = None
    for seed in ORDER_SEEDS:
        for break_start in breaks:
            (flights, unplaced), on = attempt(panels, 1.0, seed, break_start)
            key = (len(unplaced), max((f.end for f in flights), default=0))
            if best is None or key < best[0]:
                best = (key, break_start, on, flights, unplaced)
    _, plan.break_start, on, plan.flights, plan.unplaced = best
    plan.trampolines_used = trampolines if needs_trampolines else 0
    plan.below_preferred = fewest
    _settle_break(plan, on, settings)
    return plan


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
    events = [(day_start, day_start + t.setup_minutes, "Set-up"),
              (day_start + t.setup_minutes, first, "General warm-up")]
    if plan.break_start is not None:
        after = plan.break_start + t.break_minutes
        events.append((plan.break_start, after, "Break"))
        if plan.walkout_start is not None:
            events.append((after, after + t.elite_walkout_minutes, "Elite Walkout"))
            after += t.elite_walkout_minutes
        events.append((after, after + t.after_break_warmup_minutes, "Warm-up after break"))
    end = plan.last_end or first
    events.append((end, end + t.setdown_minutes, "Set-down"))
    return [(s, e, a) for s, e, a in events if e > s]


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
