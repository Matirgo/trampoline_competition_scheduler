"""
The medal count: how many gold, silver and bronze medals to order.

Rules, agreed on 10 December 2026:
- Each class gives at most one gold, one silver and one bronze. A class with
  only two entries gives gold and silver, and a class with one gives gold.
- A class is its own medal group even when it is merged into a flight with
  other classes. Four merged classes of three still need twelve medals.
- Guests don't count. They don't take a medal, and a class of two members and
  a guest gives gold and silver only.
- A synchro pair needs a medal for each gymnast, so every synchro place needs
  two medals.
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

    @property
    def places(self):
        """How many places get a medal: up to three, one for each entry that isn't a guest."""
        return min(len(MEDALS), self.entries - self.guests)

    @property
    def per_place(self):
        """Medals for each place: two for a synchro pair, otherwise one."""
        return GYMNASTS_PER_ENTRY.get(self.discipline, 1)

    def count(self, medal):
        return self.per_place if MEDALS.index(medal) < self.places else 0

    @property
    def total(self):
        return self.places * self.per_place


def guest_entries(people):
    """The entry IDs of every guest entry."""
    return {entry.entry_id for person in people.values() for entry in person.entries if entry.guest}


def count_medals(timetable, people):
    """
    The medals each class needs, as ClassMedals, by day in timetable order,
    then by discipline and level. Classes that didn't fit on the timetable are
    still counted, under the day they were given.
    """
    guests = guest_entries(people)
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
    """One row per class, for 15_Medals.csv."""
    return [{
        "Day": m.day,
        "Discipline": m.discipline,
        "Class": m.class_name,
        "Flight Group": m.flight_group,
        "Entries": m.entries,
        "Guests": m.guests,
        "Places With Medals": m.places,
        "Medals per Place": m.per_place,
        **{medal: m.count(medal) for medal in MEDALS},
        "Total": m.total,
    } for m in medals]
