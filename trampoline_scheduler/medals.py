"""
The medal count: how many gold, silver and bronze medals to order.

Rules, agreed on 10 December 2026:
- Each class gives at most one gold, one silver and one bronze. A class with
  only two entries gives gold and silver, and a class with one gives gold.
- A class is its own medal group even when it is merged into a flight with
  other classes. Four merged classes of three still need twelve medals.
- Guests don't count. They don't take a medal, and a class of two members and
  a guest gives gold and silver only. The organisers can choose to give
  guests medals too (agreed 18 December 2026).
- A synchro pair needs a medal for each gymnast, so every synchro place needs
  two medals.
- In a closed competition (agreed 18 December 2026), only the closed clubs
  can medal in the closed results. With two ceremonies per class, one open and
  one closed, each gives its own medals, if the organisers choose medals for
  it, so the count can double. The closed results count only the closed
  clubs' entries, so a class can give fewer closed medals.
"""

from dataclasses import dataclass

from .flight_groups import DISCIPLINE_ORDER

MEDALS = ("Gold", "Silver", "Bronze")
GYMNASTS_PER_ENTRY = {"TRS": 2}


@dataclass(frozen=True)
class ClassMedals:
    """The medals one class needs."""

    day: str
    discipline: str
    class_name: str
    flight_group: str
    entries: int  # Every entry, guests included.
    guests: int
    # Entries from the closed clubs (guests left out unless they get medals),
    # and which results get medals.
    closed_entries: int = 0
    guests_get_medals: bool = False
    open_medals: bool = True
    closed_medals: bool = False

    @property
    def open_places(self):
        """Places with a medal in the open results: up to three, one per entry that counts."""
        counted = self.entries if self.guests_get_medals else self.entries - self.guests
        return min(len(MEDALS), counted) if self.open_medals else 0

    @property
    def closed_places(self):
        """Places with a medal in the closed results."""
        return min(len(MEDALS), self.closed_entries) if self.closed_medals else 0

    @property
    def places(self):
        """Places with a medal, across both results."""
        return self.open_places + self.closed_places

    @property
    def per_place(self):
        """Medals for each place: two for a synchro pair, otherwise one."""
        return GYMNASTS_PER_ENTRY.get(self.discipline, 1)

    def count(self, medal):
        index = MEDALS.index(medal)
        return self.per_place * ((index < self.open_places) + (index < self.closed_places))

    @property
    def total(self):
        return self.places * self.per_place


def guest_entries(people):
    """
    The entry IDs of every guest entry. A synchro pair with a guest in it is
    a guest entry (agreed 18 December 2026), even if TrampOnline only marked
    that gymnast as a guest in another of their entries.
    """
    guests = {entry.entry_id for person in people.values() for entry in person.entries if entry.guest}
    guest_people = {person.name for person in people.values() if any(e.guest for e in person.entries)}
    guests |= {entry.entry_id for person in people.values() for entry in person.entries
               if entry.discipline == "TRS" and any(name in guest_people for name in entry.names)}
    return guests


def count_medals(timetable, people):
    """
    The medals each class needs, as ClassMedals, by day in timetable order,
    then by discipline and level. Classes that didn't fit on the timetable are
    still counted, under the day they were given.
    """
    guests = guest_entries(people)
    rules = timetable.settings.medals
    closed = {c.casefold() for c in rules.closed_clubs}
    medals = []
    for plan in timetable.days:
        found = [(group, class_info) for group in plan.groups for class_info in group.classes]
        found.sort(key=lambda item: (_discipline_rank(item[1].discipline),
                                     item[1].level if item[1].level is not None else 99,
                                     item[1].class_name))
        for group, class_info in found:
            entries = class_info.entries
            medals.append(ClassMedals(
                day=plan.day.name,
                discipline=class_info.discipline,
                class_name=class_info.class_name,
                flight_group=group.name,
                entries=len(entries),
                guests=sum(1 for entry in entries if entry.entry_id in guests),
                closed_entries=sum(1 for entry in entries if entry.club.casefold() in closed
                                   and (rules.guests_get_medals or entry.entry_id not in guests)),
                guests_get_medals=rules.guests_get_medals,
                open_medals=rules.open_medals,
                closed_medals=rules.closed_medals,
            ))
    return medals


def _discipline_rank(discipline):
    return DISCIPLINE_ORDER.index(discipline) if discipline in DISCIPLINE_ORDER else len(DISCIPLINE_ORDER)


def medal_totals(medals):
    """{"Gold": n, "Silver": n, "Bronze": n, "Total": n} across `medals`."""
    totals = {medal: sum(m.count(medal) for m in medals) for medal in MEDALS}
    totals["Total"] = sum(totals.values())
    return totals


def medal_rows(medals):
    """One row per class, for 15_Medals.csv. A closed competition adds each class's closed entries."""
    closed = any(m.closed_medals for m in medals)
    rows = [{
        "Day": m.day,
        "Discipline": m.discipline,
        "Class": m.class_name,
        "Flight Group": m.flight_group,
        "Entries": m.entries,
        "Guests": m.guests,
        "Closed Entries": m.closed_entries,
        "Places With Medals": m.places,
        "Medals per Place": m.per_place,
        **{medal: m.count(medal) for medal in MEDALS},
        "Total": m.total,
    } for m in medals]
    if not closed:
        for row in rows:
            del row["Closed Entries"]
    return rows
