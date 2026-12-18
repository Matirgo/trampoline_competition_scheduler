"""
Flight groups: what one set of judges judges.

A flight group is either one class, with all of its flights, or small classes
merged into a single flight. A class keeps the same judges for every one of
its flights, and a merged flight has one set of judges, so the judging panels
and the timetable are both built from flight groups.

Small flights are merged when [flights] merge_small_flights is true:
- only classes that are a single flight, in the same discipline, and that
  have a level (so not Disability) can be merged;
- classes and disciplines listed in [flights] keep_separate are never merged;
- the merged flight has at most max_flight_size competitors;
- it has at most two levels, which must be next to each other, and any mix of
  genders;
- classes fixed to different days are never merged;
- a merge is only made if every role on the merged flight's panel still has
  enough qualified judges who aren't competing in it. Judges need the level
  of the higher class, so merging can leave a role short.

Merging the two genders of the same level comes first. After that, the merge
that gives the fullest flight is made first, until nothing else fits.
"""

from dataclasses import dataclass, field
from itertools import combinations

from .flights import split_into_flights
from .eligibility import judges_available, qualified_judges
from .levels import LEVEL_NAMES
from .settings import Settings

DISCIPLINE_ORDER = ("TRI", "TRS", "DMT", "TUM")


@dataclass(frozen=True)
class FlightEntry:
    """One entry in a flight: one competitor, or a synchro pair."""

    entry_id: int
    class_name: str
    names: tuple
    club: str
    person_keys: tuple

    @property
    def name(self):
        return " & ".join(self.names)


@dataclass
class ClassFlights:
    """One class and its entries, split into flights."""

    discipline: str
    class_name: str
    level: int | None
    judge_level: int
    flights: list  # lists of FlightEntry, in competing order

    @property
    def entries(self):
        return [entry for flight in self.flights for entry in flight]


@dataclass
class FlightGroup:
    """One class, or merged classes, judged by the same judges throughout."""

    discipline: str
    classes: list  # ClassFlights, lowest level first
    flights: list  # lists of FlightEntry, in competing order
    panel: dict
    day: str | None = None  # The day the organisers fixed it to, if any.
    competitors: set = field(default_factory=set)  # Person keys. They can't judge this group.

    @property
    def name(self):
        return " + ".join(c.class_name for c in self.classes)

    @property
    def class_names(self):
        return [c.class_name for c in self.classes]

    @property
    def is_merged(self):
        return len(self.classes) > 1

    @property
    def levels(self):
        return sorted({c.level for c in self.classes if c.level is not None})

    @property
    def level(self):
        """The highest class level in the group, or None for an unlevelled class."""
        return max(self.levels) if self.levels else None

    @property
    def judge_level(self):
        """Judges need the level of the group's highest class."""
        return max(c.judge_level for c in self.classes)

    @property
    def entries(self):
        return [entry for flight in self.flights for entry in flight]

    @property
    def entry_count(self):
        return len(self.entries)


def class_flights(people, flight_settings=None):
    """
    Every class with its entries split into flights.

    A synchro pair is one entry. Entries are in name and club order, as in the
    organised competitor list, and split with the [flights] settings in the
    same way as the competitor workbook.
    """
    flight_settings = flight_settings or Settings().flights
    classes = {}
    entries = {}
    for person in people.values():
        for entry in person.entries:
            key = (entry.discipline, entry.class_name)
            if key not in classes:
                classes[key] = ClassFlights(entry.discipline, entry.class_name, entry.level,
                                            entry.judge_level, [])
                entries[key] = {}
            found = entries[key].setdefault(entry.entry_id, (entry.names or (person.name,), {}, person.club))
            found[1][person.name] = person.key

    for key, class_info in classes.items():
        ordered = sorted(
            (FlightEntry(entry_id, class_info.class_name, tuple(names), club,
                         tuple(keys[name] for name in names if name in keys))
             for entry_id, (names, keys, club) in entries[key].items()),
            key=lambda e: (_entry_name(e), e.club))
        class_info.flights = [list(flight) for flight in split_into_flights(
            ordered, flight_settings.max_flight_size, flight_settings.single_flight_limit)]
    return list(classes.values())


def _entry_name(entry):
    """The entry's name as written in the competitor list: "Ann Byrne & Cara Dunne" for a pair."""
    return " & ".join(entry.names)


def build_flight_groups(people, settings=None):
    """Every flight group in the competition, in discipline and level order."""
    settings = settings or Settings()
    pinned = {name: day.name for day in settings.days for name in day.classes}
    pinned.update({fix.class_name: fix.day for fix in settings.fixed if fix.day})
    all_classes = class_flights(people, settings.flights)
    judges = judges_available(people, settings)
    groups = []

    for discipline in sorted({c.discipline for c in all_classes},
                             key=lambda d: DISCIPLINE_ORDER.index(d) if d in DISCIPLINE_ORDER else 99):
        classes = [c for c in all_classes if c.discipline == discipline]
        mergeable, alone = [], []
        for class_info in classes:
            keep_separate = settings.flights.keep_separate
            if (settings.flights.merge_small_flights and class_info.level is not None
                    and class_info.class_name not in keep_separate and discipline not in keep_separate
                    and len(class_info.flights) == 1
                    and len(class_info.entries) <= settings.flights.max_flight_size):
                mergeable.append([class_info])
            else:
                alone.append([class_info])

        def has_judges(members, discipline=discipline):
            return enough_judges(_group(discipline, members, settings, pinned), judges, settings)

        for members in _merge(mergeable, settings.flights.max_flight_size, pinned, has_judges) + alone:
            groups.append(_group(discipline, members, settings, pinned))

    return sorted(groups, key=_order)


def enough_judges(group, judges, settings):
    """Whether every role on the group's panel has enough qualified judges."""
    return all(
        len(qualified_judges(judges, role, group.discipline, group.judge_level, group.competitors, settings))
        >= needed
        for role, needed in group.panel.items() if needed
    )


def _merge(candidates, cap, pinned, has_judges):
    """Merge lists of classes, best merge first, until no more merges fit."""
    candidates = [list(members) for members in candidates]
    while True:
        best = None
        for a, b in combinations(range(len(candidates)), 2):
            members = candidates[a] + candidates[b]
            levels = {c.level for c in members}
            size = sum(len(c.entries) for c in members)
            days = {pinned[c.class_name] for c in members if c.class_name in pinned}
            if size > cap or len(levels) > 2 or max(levels) - min(levels) > 1 or len(days) > 1:
                continue
            if not has_judges(members):
                continue
            key = (len(levels) > 1, -size, min(levels))  # Same level first, then the fullest flight.
            if best is None or key < best[0]:
                best = (key, a, b)
        if best is None:
            return candidates
        _, a, b = best
        candidates[a] = candidates[a] + candidates[b]
        del candidates[b]


def _group(discipline, members, settings, pinned):
    members = sorted(members, key=lambda c: (c.level, c.class_name))
    if len(members) == 1:
        flights = [list(flight) for flight in members[0].flights]
    else:
        flights = [[entry for c in members for entry in c.entries]]

    panel = {}
    for class_info in members:
        for role, count in settings.judging.panel_for(discipline, class_info.level).items():
            panel[role] = max(panel.get(role, 0), count)

    days = {pinned[c.class_name] for c in members if c.class_name in pinned}
    group = FlightGroup(discipline, members, flights, panel, day=next(iter(days), None))
    group.competitors = {key for entry in group.entries for key in entry.person_keys}
    return group


def _order(group):
    return (DISCIPLINE_ORDER.index(group.discipline) if group.discipline in DISCIPLINE_ORDER else 99,
            group.level if group.level is not None else 99, group.name)


def flight_table(groups):
    """One row per flight, for 10_Flights.csv."""
    rows = []
    for group in groups:
        for number, flight in enumerate(group.flights, start=1):
            rows.append({
                "Discipline": group.discipline,
                "Flight Group": group.name,
                "Merged": "Yes" if group.is_merged else "No",
                "Flight": number,
                "Flights in Group": len(group.flights),
                "Competitors": len(flight),
                "Judge Level": LEVEL_NAMES[group.judge_level],
                "Day": group.day,
                "Entries": "; ".join(f"{e.name} ({e.club})" for e in flight),
            })
    return rows
