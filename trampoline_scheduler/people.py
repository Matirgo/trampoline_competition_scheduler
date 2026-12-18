"""
One record per person, linking what they compete in with what they can judge.

The competitor and judge files share no ID, so people are matched on a
normalised name and club. Anything that can't be matched cleanly is listed in
a MatchReport so the organiser can resolve it.

Two different people can share a name and club (agreed 18 December 2026):
- A name and club entered twice in one discipline (not synchro) is taken as
  two competitors. Their entries are shared out in file order.
- Competitors and judges with the same name and club are linked by level:
  the highest-level competitor with the highest-level judge, and so on. With
  the same level, the first in each file go together.
- Either way, it is flagged, and the organisers can change any link with
  `links` ({judge id: person key, or None for someone not competing}).
- The second person with a name and club has the key (name, club, 2), the
  third (name, club, 3), and so on.
"""

import difflib
from collections import Counter
import re
import unicodedata
from dataclasses import dataclass, field

import pandas as pd

from .levels import LEVEL_NAMES, judge_level, parse_class_name, yes_no
from .settings import Settings

# Judging roles a judge can be assigned to.
ROLES = (
    "recorder", "manual_scorekeeper", "digital_scorekeeper", "marshal",
    "execution", "difficulty", "chair", "synchro", "hd", "time_of_flight",
)

# Roles that run the same way in every discipline.
ANY_DISCIPLINE_ROLES = {"recorder", "manual_scorekeeper", "digital_scorekeeper", "marshal"}

# Day names a judge's availability can mention.
DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

# Roles that have a level, judged on the shared level scale.
LEVELLED_ROLES = {"execution", "difficulty", "chair"}

# Roles that only exist on a trampoline.
TRAMPOLINE_ONLY_ROLES = {"hd", "time_of_flight"}

# Organiser preference columns: blank = no preference, X (or 0) = avoid,
# P (or 1) = prefer. pref_judging covers every role. pref_all_day = P means
# the judge is happy to judge all day with no break. pref_strength, 1 to
# 100, is how much the marks count (see preferences.py).
PREFERENCE_COLUMNS = [
    "pref_judging", "pref_recorder", "pref_marshal", "pref_judge_form", "pref_judge_difficulty",
    "pref_judge_synchro", "pref_judge_hd", "pref_judge_time", "pref_judge_chair",
    "pref_judge_dmt", "pref_judge_tum", "pref_all_day", "pref_strength",
]


def normalise(text):
    """Lower-case text with accents standardised and extra spaces removed."""
    text = unicodedata.normalize("NFC", str(text))
    return re.sub(r"\s+", " ", text).strip().casefold()


def person_key(name, club):
    """The key two records must share to count as the same person."""
    return normalise(name), normalise(club)


def split_synchro_names(name):
    """The two names in a synchro entry such as "Ann Byrne &  Cara Dunne"."""
    return [part.strip() for part in str(name).split("&") if part.strip()]


def _optional_int(value):
    return None if pd.isna(value) else int(value)


def _recorder_type(value, kind):
    """Whether a recorder answer covers `kind` ("manual" or "computer")."""
    if not yes_no(value):
        return False
    text = str(value).casefold()
    return kind in text or "either" in text or not ("manual" in text or "computer" in text)


def _optional_text(value):
    return None if pd.isna(value) or not str(value).strip() else str(value).strip()


@dataclass(frozen=True)
class Entry:
    """
    One competition entry. Synchro entries appear on both partners.

    `level` is the level in the class name, or None for a class such as
    Disability. `judge_level` is the judge level the class needs, from
    the settings.
    """

    entry_id: int
    discipline: str
    class_name: str
    level: int | None
    category: str | None
    judge_level: int
    flight: int | None = None
    partner: str | None = None
    team: str | None = None
    guest: bool = False
    # Everyone in the entry, in the order TrampOnline gives them: one name, or
    # both names of a synchro pair.
    names: tuple = ()


@dataclass(frozen=True)
class JudgeProfile:
    """What one person can judge, from the TrampOnline judge file."""

    judge_id: int
    recorder: bool
    marshal: bool
    execution: int | None
    difficulty: int | None
    chair: int | None
    synchro: bool
    hd: bool
    time_of_flight: bool
    dmt: bool
    tum: bool
    preferred_role: str | None = None
    availability: str | None = None
    qualifications: dict = field(default_factory=dict)
    notes: str | None = None
    # TrampOnline's recorder answer is "Yes - Manual", "Yes - Computer" or
    # "Yes - Either". Manual scorekeepers keep the paper score sheet and
    # digital scorekeepers the computer.
    manual_scorekeeper: bool = False
    digital_scorekeeper: bool = False
    # The name and club as written in the judge file, which can differ from
    # the competitor file's when the organisers link them by hand.
    file_name: str | None = None
    file_club: str | None = None

    @classmethod
    def from_row(cls, row):
        return cls(
            judge_id=int(row["id"]),
            recorder=yes_no(row["recorder"]),
            marshal=yes_no(row["marshal"]),
            execution=judge_level(row["judge_form"]),
            difficulty=judge_level(row["judge_difficulty"]),
            chair=judge_level(row["judge_chair"]),
            synchro=yes_no(row["judge_synchro"]),
            hd=yes_no(row["judge_hd"]),
            time_of_flight=yes_no(row["judge_time"]),
            dmt=yes_no(row["judge_dmt"]),
            tum=yes_no(row["judge_tum"]),
            preferred_role=_optional_text(row["prefer_tri"]),
            availability=_optional_text(row["judge_availability"]),
            qualifications={
                d: q for d in ("tri", "dmt", "tum")
                if (q := _optional_text(row[f"qual_{d}"])) is not None
            },
            notes=_optional_text(row["judge_notes"]),
            manual_scorekeeper=_recorder_type(row["recorder"], "manual"),
            digital_scorekeeper=_recorder_type(row["recorder"], "computer"),
            file_name=str(row["name"]).strip(),
            file_club=str(row["club"]).strip(),
        )

    def available_on(self, day):
        """
        Whether the judge said they're available on `day` ("Saturday").

        "All weekend" and a blank answer count as every day. Otherwise the day
        must be named, as in "Saturday only" or "Saturday and Sunday".
        """
        text = (self.availability or "").casefold()
        if not text or "all" in text:
            return True
        if not any(name in text for name in DAY_NAMES):
            return True  # An answer with no day in it is reported, not guessed at.
        return day.strip().casefold() in text

    @property
    def availability_is_clear(self):
        """False when the availability answer is blank or names no day, so it should be checked."""
        text = (self.availability or "").casefold()
        return bool(text) and ("all" in text or any(name in text for name in DAY_NAMES))

    def can_judge(self, role, discipline, level):
        """
        Whether this judge can take `role` on a class in `discipline` that
        needs judges of `level` (an Entry's `judge_level`).

        - Recorder and marshal work the same in every discipline.
        - DMT and TUM need the judge to have said yes to that discipline.
          TrampOnline has no DMT/TUM levels for judges, so their TRI level for
          the role is used instead.
        - HD and time of flight only exist on a trampoline (TRI and TRS).
        - Synchro only exists in TRS.
        """
        if role not in ROLES:
            raise ValueError(f"Unknown judging role: {role!r}")
        if level not in LEVEL_NAMES:
            raise ValueError(f"Judge level must be from 1 to 6, not {level!r}")

        if role in ANY_DISCIPLINE_ROLES:
            return getattr(self, role)

        if discipline == "DMT" and not self.dmt:
            return False
        if discipline == "TUM" and not self.tum:
            return False
        if role in TRAMPOLINE_ONLY_ROLES:
            return discipline in ("TRI", "TRS") and getattr(self, role)
        if role == "synchro":
            return discipline == "TRS" and self.synchro

        judge_role_level = getattr(self, role)
        return judge_role_level is not None and judge_role_level >= level


def numbered_key(base, number):
    """The key of the `number`th person (from 1) with the name and club in `base`."""
    return base if number == 1 else (*base, number)


@dataclass
class Person:
    """Someone at the competition: a competitor, a judge, or both."""

    name: str
    club: str
    entries: list = field(default_factory=list)
    judging: JudgeProfile | None = None
    # person_key(name, club), with a number for the second person with the
    # same name and club onwards.
    key: tuple = None

    def __post_init__(self):
        if self.key is None:
            self.key = person_key(self.name, self.club)

    @property
    def number(self):
        """1 for the first person with this name and club, 2 for the second..."""
        return self.key[2] if len(self.key) > 2 else 1

    @property
    def label(self):
        """The name, with a number when someone else has the same name and club: "Ann Byrne (2)"."""
        return self.name if self.number == 1 else f"{self.name} ({self.number})"

    @property
    def top_level(self):
        """The highest level they compete at, 0 if none."""
        return max((e.level or 0 for e in self.entries), default=0)

    @property
    def is_competing(self):
        return bool(self.entries)

    def entries_in(self, discipline):
        return [e for e in self.entries if e.discipline == discipline]

    def competes_in(self, discipline, class_name):
        """Whether this person competes in this class, so can't judge it."""
        return any(e.discipline == discipline and e.class_name == class_name for e in self.entries)


@dataclass
class MatchReport:
    """Records the organiser should check after matching the two files."""

    competitors_without_judging: list = field(default_factory=list)
    judges_without_entries: list = field(default_factory=list)
    # More than one competitor or judge with a name and club, linked by level.
    same_name_and_club: list = field(default_factory=list)
    # Links the organisers chose that couldn't be used.
    links_not_used: list = field(default_factory=list)
    unknown_levels: list = field(default_factory=list)
    synchro_levels_apart: list = field(default_factory=list)

    @property
    def is_clean(self):
        return not any(vars(self).values())

    def rows(self):
        """The report as rows of (issue, name, club, detail) for a CSV."""
        issues = [
            ("Competitor has no judging entry", self.competitors_without_judging),
            ("Judge has no competition entry", self.judges_without_entries),
            ("Same name and club: check who is who", self.same_name_and_club),
            ("Link not used", self.links_not_used),
            ("Class has no level", self.unknown_levels),
            ("Synchro gymnast in levels more than one apart", self.synchro_levels_apart),
        ]
        return [
            {"Issue": issue, "Name": name, "Club": club, "Detail": detail}
            for issue, items in issues
            for name, club, detail in items
        ]


def _entries_from_row(row, settings):
    """The people and entries in one competitor row. A synchro row gives two."""
    discipline = str(row["Discipline"]).strip()
    class_name = str(row["ClassName"]).strip()
    level, category = parse_class_name(discipline, class_name)
    names = split_synchro_names(row["Name"]) if discipline == "TRS" else [str(row["Name"]).strip()]

    for name in names:
        partner = next((other for other in names if other != name), None)
        yield name, Entry(
            entry_id=int(row["ID"]),
            discipline=discipline,
            class_name=class_name,
            level=level,
            category=category,
            judge_level=settings.judging.judge_level_needed(class_name, level),
            flight=_optional_int(row.get("flight")),
            partner=partner,
            team=_optional_text(row.get("Team")),
            guest=bool(row.get("Guest")) if pd.notna(row.get("Guest")) else False,
            names=tuple(names),
        )


def judging_breadth(profile):
    """How much a judge can do: their highest CJP, DD or Execution level, then the number of roles they can take."""
    roles = sum(bool(getattr(profile, role)) for role in ROLES)
    return judge_top_level(profile), roles


def judge_order(people):
    """
    Everyone in the judge file, in the order the app lists them: A to Z by
    name, then club, then whoever competes at a lower level, then whoever
    can judge less (agreed 18 December 2026). Returns (judges, ties), where
    ties are groups that are the same on all four and can't be told apart.
    """
    def key(person):
        name = person.judging.file_name or person.name
        club = person.judging.file_club or person.club
        return (normalise(name), normalise(club), person.top_level, judging_breadth(person.judging))

    judges = sorted((p for p in people.values() if p.judging is not None), key=key)
    groups = {}
    for person in judges:
        groups.setdefault(key(person), []).append(person)
    return judges, [same for same in groups.values() if len(same) > 1]


def judge_top_level(profile):
    """A judge's highest level for CJP, DD or Execution, 0 if none."""
    return max(profile.execution or 0, profile.difficulty or 0, profile.chair or 0)


def build_people(competitors, judges, settings=None, links=None):
    """
    Match the competitor and judge data frames into one Person per person.

    `settings` gives the judge level each class needs (default: Settings()).
    `links` overrides the matching: {judge id: person key of the competitor
    they are, or None if they aren't competing}. Returns (people, report).
    `people` is a dict keyed by Person.key, in the order people first
    appear: competitors first, then judges who don't compete.
    """
    settings = settings or Settings()
    links = links or {}
    people = {}
    report = MatchReport()

    # Competitors, with everyone's entries in file order under their name and club.
    found = {}
    for _, row in competitors.iterrows():
        club = str(row["Club"]).strip()
        for name, entry in _entries_from_row(row, settings):
            found.setdefault(person_key(name, club), (name, club, []))[2].append(entry)
            if entry.level is None:
                report.unknown_levels.append((
                    name, club,
                    f"{entry.discipline}: {entry.class_name}. Judges need "
                    f"{LEVEL_NAMES[entry.judge_level]} or above (set in config/competition.toml)",
                ))
    competitors_by_key = {}
    for base, (name, club, entries) in found.items():
        # TRI, DMT and TUM allow one entry each, so a second is someone else.
        # Synchro allows several partners, so it can't tell.
        count = max(Counter(e.discipline for e in entries if e.discipline != "TRS").values(), default=1)
        same = [Person(name=name, club=club, key=numbered_key(base, n)) for n in range(1, count + 1)]
        taken = Counter()
        for entry in entries:
            index = 0 if entry.discipline == "TRS" else taken[entry.discipline]
            taken[entry.discipline] += entry.discipline != "TRS"
            same[index].entries.append(entry)
        for person in same:
            people[person.key] = person
        competitors_by_key[base] = same

    # Judges the organisers linked by hand go first.
    rows = [(str(row["name"]).strip(), str(row["club"]).strip(), JudgeProfile.from_row(row))
            for _, row in judges.iterrows()]
    automatic = {}
    set_by_hand = set()
    for name, club, profile in rows:
        if profile.judge_id in links:
            target = links[profile.judge_id]
            target = tuple(target) if target is not None else None
            if target is None:
                set_by_hand.add(profile.judge_id)
                continue
            person = people.get(target)
            if person is not None and person.judging is None and person.is_competing:
                person.judging = profile
                set_by_hand.add(profile.judge_id)
                continue
            report.links_not_used.append((name, club, f"judge id {profile.judge_id}: the competitor chosen "
                                                      "isn't in the competitor file or already has a judge"))
        automatic.setdefault(person_key(name, club), []).append((name, club, profile))

    # Then the rest, by name and club. With more than one either side, the
    # highest levels go together.
    for base, same_judges in automatic.items():
        free = [p for p in competitors_by_key.get(base, []) if p.judging is None]
        if len(free) > 1 or len(same_judges) > 1:
            free = sorted(free, key=lambda p: -p.top_level)
            same_judges = sorted(same_judges, key=lambda j: -judge_top_level(j[2]))
            pairs = [f"{p.label} ({', '.join(e.class_name for e in p.entries)}) is judge id {j[2].judge_id}"
                     for p, j in zip(free, same_judges)]
            detail = (f"{len(competitors_by_key.get(base, []))} competitor(s) and {len(same_judges)} judge(s) "
                      "with this name and club, linked by level")
            name, club = same_judges[0][0], same_judges[0][1]
            report.same_name_and_club.append(
                (name, club, detail + (": " + "; ".join(pairs) if pairs else "") + ". Check who is who"))
        for person, (_, _, profile) in zip(free, same_judges):
            person.judging = profile
        for name, club, profile in same_judges[len(free):]:
            _judge_only(people, name, club, profile)
            report.judges_without_entries.append((name, club, ""))
    for name, club, profile in rows:
        if profile.judge_id in set_by_hand and links[profile.judge_id] is None:
            _judge_only(people, name, club, profile)
    # Competitors twice in a discipline with no judge of that name are flagged too.
    flagged = {(normalise(n), normalise(c)) for n, c, _ in report.same_name_and_club}
    for base, same in competitors_by_key.items():
        if len(same) > 1 and base not in flagged:
            report.same_name_and_club.append((same[0].name, same[0].club, (
                f"{len(same)} competitors with this name and club, entered twice in one discipline. "
                "Taken as different people: check who is who")))

    unmatched_judges = [p for p in people.values() if not p.is_competing]
    for person in people.values():
        if person.is_competing and person.judging is None:
            hint = _possible_match(person, unmatched_judges)
            report.competitors_without_judging.append(
                (person.name, person.club, f"Possible match: {hint}" if hint else ""))

    for person in people.values():
        detail = synchro_levels_apart(person)
        if detail:
            report.synchro_levels_apart.append((person.name, person.club, detail))

    return people, report


def _judge_only(people, name, club, profile):
    """Add someone who judges but doesn't compete, numbered if the name and club are taken."""
    base, number = person_key(name, club), 1
    while numbered_key(base, number) in people:
        number += 1
    person = Person(name=name, club=club, judging=profile, key=numbered_key(base, number))
    people[person.key] = person
    return person


# A synchro gymnast in two levels should be in levels at most this far apart.
SYNCHRO_LEVEL_GAP = 1


def synchro_levels_apart(person):
    """
    A note if a synchro gymnast is entered in levels more than one apart, or
    None. Entering the same level twice, or two levels next to each other, is
    fine. This is only flagged for the organisers to decide on; the entries
    are still scheduled.
    """
    entries = {e.level: e.class_name for e in person.entries if e.discipline == "TRS" and e.level is not None}
    if len(entries) < 2 or max(entries) - min(entries) <= SYNCHRO_LEVEL_GAP:
        return None
    classes = " and ".join(entries[level] for level in sorted(entries))
    return (f"Entered in {classes}. Synchro gymnasts are usually at most one level apart, "
            "so check with the organisers. Both entries are still scheduled")


def _possible_match(person, unmatched_judges, cutoff=0.85):
    """The name of an unmatched judge in the same club with a very similar name, if any."""
    same_club = {normalise(j.name): j.name for j in unmatched_judges
                 if normalise(j.club) == normalise(person.club)}
    close = difflib.get_close_matches(normalise(person.name), list(same_club), n=1, cutoff=cutoff)
    return same_club[close[0]] if close else None


def people_table(people):
    """
    One row per person, as planned in the notebook: a ClassName and flight
    column per discipline, the synchro partner, the judging columns, and
    blank organiser preference columns.
    """
    rows = []
    for person in people.values():
        row = {"Name": person.name, "Club": person.club}
        for discipline in ("TRI", "DMT", "TUM", "TRS"):
            entries = person.entries_in(discipline)
            row[f"ClassName {discipline}"] = "; ".join(e.class_name for e in entries) or None
            flights = [str(e.flight) for e in entries if e.flight is not None]
            row[f"flight {discipline}"] = "; ".join(flights) or None
        row["Synchro Pair"] = "; ".join(e.partner for e in person.entries_in("TRS") if e.partner) or None

        judging = person.judging
        row["judge_id"] = judging.judge_id if judging else None
        for attribute in ("recorder", "marshal", "execution", "difficulty", "chair",
                          "synchro", "hd", "time_of_flight", "dmt", "tum"):
            row[attribute] = getattr(judging, attribute) if judging else None
        row["preferred_role"] = judging.preferred_role if judging else None
        row["availability"] = judging.availability if judging else None
        for column in PREFERENCE_COLUMNS:
            row[column] = None
        rows.append(row)

    return pd.DataFrame(rows)
