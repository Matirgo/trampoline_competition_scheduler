"""
One record per person, linking what they compete in with what they can judge.

The competitor and judge files share no ID, so people are matched on a
normalised name and club. Anything that can't be matched cleanly is listed in
a MatchReport so the organiser can resolve it.
"""

import difflib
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

# Organiser preference columns: blank = no preference, 0 = avoid, 1 = prefer.
# pref_all_day = 1 means the judge is happy to judge all day with no break.
PREFERENCE_COLUMNS = [
    "pref_recorder", "pref_marshal", "pref_judge_form", "pref_judge_difficulty",
    "pref_judge_synchro", "pref_judge_hd", "pref_judge_time", "pref_judge_chair",
    "pref_judge_dmt", "pref_judge_tum", "pref_all_day",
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


@dataclass
class Person:
    """Someone at the competition: a competitor, a judge, or both."""

    name: str
    club: str
    entries: list = field(default_factory=list)
    judging: JudgeProfile | None = None

    @property
    def key(self):
        return person_key(self.name, self.club)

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
    duplicate_competitors: list = field(default_factory=list)
    duplicate_judges: list = field(default_factory=list)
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
            ("Same name and club entered twice in one discipline", self.duplicate_competitors),
            ("Same name and club in the judge file twice", self.duplicate_judges),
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


def build_people(competitors, judges, settings=None):
    """
    Match the competitor and judge data frames into one Person per person.

    `settings` gives the judge level each class needs (default: Settings()).
    Returns (people, report). `people` is a dict keyed by person_key, in the
    order people first appear: competitors first, then judges who don't
    compete.
    """
    settings = settings or Settings()
    people = {}
    report = MatchReport()
    seen_individual_entries = set()

    for _, row in competitors.iterrows():
        club = str(row["Club"]).strip()
        for name, entry in _entries_from_row(row, settings):
            key = person_key(name, club)
            person = people.setdefault(key, Person(name=name, club=club))
            person.entries.append(entry)

            if entry.level is None:
                report.unknown_levels.append((
                    name, club,
                    f"{entry.discipline}: {entry.class_name}. Judges need "
                    f"{LEVEL_NAMES[entry.judge_level]} or above (set in config/competition.toml)",
                ))
            # TRI, DMT and TUM allow one entry each; TRS allows several partners.
            if entry.discipline != "TRS":
                slot = (key, entry.discipline)
                if slot in seen_individual_entries:
                    report.duplicate_competitors.append((name, club, entry.discipline))
                seen_individual_entries.add(slot)

    judge_keys = set()
    for _, row in judges.iterrows():
        name, club = str(row["name"]).strip(), str(row["club"]).strip()
        key = person_key(name, club)
        if key in judge_keys:
            report.duplicate_judges.append((name, club, f"judge id {int(row['id'])}"))
            continue
        judge_keys.add(key)

        person = people.get(key)
        if person is None:
            person = people[key] = Person(name=name, club=club)
            report.judges_without_entries.append((name, club, ""))
        person.judging = JudgeProfile.from_row(row)

    unmatched_judges = [people[person_key(name, club)] for name, club, _ in report.judges_without_entries]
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
