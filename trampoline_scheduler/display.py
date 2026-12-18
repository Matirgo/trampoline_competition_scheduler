"""
Display judges (agreed 18 December 2026).

Anyone in the judge file can judge the display, whatever they signed up for,
as long as they're there that day. It has nothing to do with using as few
judges as possible: it's a separate panel.

- The head judge is the organisers' choice, or else the most experienced:
  the highest level they compete or judge at (not necessarily both).
- The rest are picked at random, one at a time, each time taking whoever
  adds most variety to the panel: a club not on it yet, men and women,
  someone from a discipline not on it yet (such as only DMT or tumbling),
  a level not on it yet, and someone who only judges.
- Nobody from a club performing in the display, unless there's no other
  way. Then it's flagged.
- Or the places are left blank, to be filled in by hand.
"""

import random
from dataclasses import dataclass, field

from .levels import LEVEL_NAMES
from .people import judge_top_level
from .settings import DISPLAY_BLANK, HEAD_JUDGE_AUTO

HEAD = "Head judge"


@dataclass
class DisplayPlace:
    role: str  # "Head judge", "Judge 1"...
    person: object = None  # Person, or None when left blank
    note: str = ""


@dataclass
class DisplayPanel:
    day: str
    clubs: tuple
    places: list = field(default_factory=list)
    notes: list = field(default_factory=list)  # (issue, detail)


def experience(person):
    """The highest level someone competes or judges at, then the other, for choosing a head judge."""
    competing = person.top_level
    judging = judge_top_level(person.judging) if person.judging else 0
    return max(competing, judging), min(competing, judging)


def _sex(person):
    categories = {e.category for e in person.entries if e.category in ("Men", "Women")}
    return next(iter(categories)) if len(categories) == 1 else None


def _disciplines(person):
    return frozenset(e.discipline for e in person.entries) or frozenset({"judge only"})


def _band(person):
    level = experience(person)[0]
    return "low" if level <= 2 else "middle" if level <= 4 else "high"


def variety(person, chosen, performing):
    """How much `person` would add to the `chosen` panel: higher is better."""
    score = 0.0
    if person.club.casefold() not in {p.club.casefold() for p in chosen}:
        score += 3
    sex = _sex(person)
    if sex and sex not in {_sex(p) for p in chosen}:
        score += 2
    if _disciplines(person) not in {_disciplines(p) for p in chosen}:
        score += 2
    if _band(person) not in {_band(p) for p in chosen}:
        score += 2
    if person.club.casefold() in performing:
        score -= 100  # Only if there's no other way.
    return score


def _find(name, candidates):
    folded = name.strip().casefold()
    return next((p for p in candidates if folded in (p.label.casefold(), p.name.casefold())), None)


def choose_display_judges(people, settings):
    """The display's judging panel, or None with no display."""
    display = settings.display
    day = settings.display_day
    if day is None:
        return None
    panel = DisplayPanel(day.name, display.clubs)
    performing = {c.casefold() for c in display.clubs}
    candidates = [p for p in people.values() if p.judging is not None and p.judging.available_on(day.name)]
    rng = random.Random(display.judge_seed)
    rng.shuffle(candidates)  # Picked at random, among equals.

    head = None
    if display.head_judge != HEAD_JUDGE_AUTO:
        head = _find(display.head_judge, candidates)
        if head is None:
            panel.notes.append(("Display head judge", f"{display.head_judge} isn't in the judge file or isn't "
                                                      f"available on {day.name}, so one was chosen"))
    if head is None and display.judge_choice != DISPLAY_BLANK and candidates:
        head = max(candidates, key=lambda p: (p.club.casefold() not in performing, experience(p)))
    panel.places.append(DisplayPlace(HEAD, head))

    chosen = [head] if head else []
    for number in range(1, display.judges):
        place = DisplayPlace(f"Judge {number}")
        if display.judge_choice != DISPLAY_BLANK:
            left = [p for p in candidates if p not in chosen]
            if left:
                place.person = max(left, key=lambda p: variety(p, chosen, performing))
                chosen.append(place.person)
        panel.places.append(place)

    for place in panel.places:
        person = place.person
        if person is not None and person.club.casefold() in performing:
            place.note = f"From {person.club}, which is in the display"
            panel.notes.append(("Display judge from a performing club",
                                f"{person.label} ({person.club}) judges the display, as there's nobody else"))
        elif person is None and display.judge_choice != DISPLAY_BLANK:
            place.note = "Nobody available"
            panel.notes.append(("Display place not filled", f"{place.role}: not enough judges on {day.name}"))
    return panel


def display_rows(panel):
    """One row per place, for 16_Display_Judges.csv."""
    if panel is None:
        return []
    rows = []
    for place in panel.places:
        person = place.person
        rows.append({
            "Day": panel.day,
            "Role": place.role,
            "Name": person.label if person else None,
            "Club": person.club if person else None,
            "Competes in": ", ".join(e.class_name for e in person.entries) if person else None,
            "Judges up to": (LEVEL_NAMES.get(judge_top_level(person.judging)) if person and person.judging
                             and judge_top_level(person.judging) else None),
            "Note": place.note or None,
        })
    return rows
