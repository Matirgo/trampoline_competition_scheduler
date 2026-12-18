"""
The organisers' judge preferences: who they would like to judge, and who not.

For each judge, and for any role or discipline, the organisers choose one of
(agreed 18 December 2026):

- Always choose first if possible: chosen first whenever they can take the place.
- Prefer: chosen before judges with no preference.
- Normal: no preference. This is the default, and blank means the same.
- Last resort: only used once every other way of filling the place has been
  tried, even a judge a level below.
- Never: never used for it, even if that leaves the place empty.

When several apply to a place (Judging, the role, DMT or tumbling), Never
wins, then Last resort, then Always, then Prefer. "All day" = Yes means the
judge is happy to judge all day with no break.

Older sheets still work: P (or 1, yes) is Prefer and X (or 0, no) is Last
resort, and with a strength of 100, P is Always and X is Never.

Preferences are kept as {person key: {column: value}}, with the pref_
columns below. A row with a judge ID in the file is kept under
("judge_id", id) instead, which tells apart two judges with the same name
and club. resolve_preferences turns those into person keys.
"""

from pathlib import Path

import pandas as pd

from .people import person_key

ALWAYS, PREFER, NORMAL, LAST_RESORT, NEVER = "always", "prefer", "normal", "last_resort", "never"
# The choices as the organisers see them, most wanted first.
CHOICES = {
    ALWAYS: "Always choose first if possible",
    PREFER: "Prefer",
    NORMAL: "Normal",
    LAST_RESORT: "Last resort",
    NEVER: "Never",
}
YES = "Yes"

STRENGTH = "pref_strength"  # Only read, from older sheets.
ALL_DAY = "pref_all_day"
JUDGE_ID = "Judge ID"

# The sheet's column names for the pref_ columns, in the order they're shown.
SHEET_COLUMNS = {
    "Judging": "pref_judging",  # Any role.
    "CJP": "pref_judge_chair",
    "DD": "pref_judge_difficulty",
    "Execution": "pref_judge_form",
    "HD": "pref_judge_hd",
    "Synchro": "pref_judge_synchro",
    "Time of Flight": "pref_judge_time",
    "Marshal": "pref_marshal",
    "Scorekeeper": "pref_recorder",
    "DMT": "pref_judge_dmt",
    "Tumbling": "pref_judge_tum",
    "All day": ALL_DAY,
}
MARK_COLUMNS = tuple(SHEET_COLUMNS.values())

TIP = ("For any judge, choose how much you want them to judge: Always choose first if possible, Prefer, Normal "
       "(no preference, the same as leaving it blank), Last resort (only once every other way has been tried, even "
       "a judge a level below) or Never. Use the Judging column for every role, or a role's own column. Choose Yes "
       "under All day for someone happy to judge all day with no break.")

_ALIASES = {
    ALWAYS: ("always", "always choose first if possible", "always first", "first"),
    PREFER: ("prefer", "p", "1", "1.0", "yes", "y", "true"),
    NORMAL: ("normal", ""),
    LAST_RESORT: ("last resort", "last_resort", "x", "0", "0.0", "no", "n", "avoid", "false"),
    NEVER: ("never",),
}


def _blank(value):
    return value is None or (not isinstance(value, str) and pd.isna(value))


def mark_value(value):
    """ALWAYS, PREFER, LAST_RESORT or NEVER for a choice, or None for Normal, blank or anything else."""
    if _blank(value):
        return None
    text = str(value).strip().casefold()
    for choice, names in _ALIASES.items():
        if text in names:
            return None if choice == NORMAL else choice
    return None


def mark_text(value):
    """The choice's wording for the sheet, "" for Normal."""
    return "" if value in (None, NORMAL) else CHOICES.get(value, "")


def all_day_value(value):
    """True for Yes (or P, 1), None otherwise."""
    return True if mark_value(value) in (PREFER, ALWAYS) else None


def _strength(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def row_values(row):
    """The pref_ values in one row of a sheet, by pref_ or sheet column name."""
    values, strength = {}, None
    for column, value in row.items():
        column = str(column).strip()
        name = SHEET_COLUMNS.get(column, column)
        if column.casefold() == "strength" or name == STRENGTH:
            strength = _strength(value)
            continue
        if not name.startswith("pref_"):
            continue
        parsed = all_day_value(value) if name == ALL_DAY else mark_value(value)
        if parsed is not None:
            values[name] = parsed
    if strength is not None and strength >= 100:  # An older sheet's strongest P or X.
        values = {k: ALWAYS if v == PREFER else NEVER if v == LAST_RESORT else v for k, v in values.items()}
    return values


def preferences_from_frame(frame):
    """Preferences from a table with Name, Club, an optional Judge ID and pref_ or sheet columns."""
    preferences = {}
    for _, row in frame.iterrows():
        name = str(row.get("Name") if pd.notna(row.get("Name")) else "").strip()
        club = str(row.get("Club") if pd.notna(row.get("Club")) else "").strip()
        judge_id = row.get(JUDGE_ID)
        values = row_values(row)
        if not values:
            continue
        if judge_id is not None and pd.notna(judge_id) and str(judge_id).strip():
            preferences[("judge_id", int(float(judge_id)))] = values
        elif name:
            preferences[person_key(name, club)] = values
    return preferences


def load_preferences(path):
    """
    Preferences from a CSV or Excel file, such as the preferences sheet the
    app gives, or a copy of 07_People.csv with the pref_ columns filled in.
    Returns {} when there is no file.
    """
    if path is None or not Path(path).exists():
        return {}
    path = Path(path)
    if path.suffix.casefold() in (".xlsx", ".xls"):
        frame = _with_header(pd.read_excel(path, dtype=object, header=None,
                                           engine="calamine"))
    else:
        frame = pd.read_csv(path, dtype=object, encoding="utf-8-sig", keep_default_na=False)
    return preferences_from_frame(frame)


def _with_header(frame):
    """The table under its header row, the first with Name in it, below any tips at the top."""
    for index, row in frame.iterrows():
        if any(str(value).strip() == "Name" for value in row.values):
            table = frame.iloc[index + 1:].copy()
            table.columns = [str(value).strip() for value in row.values]
            return table.reset_index(drop=True)
    return frame.iloc[0:0]


def resolve_preferences(preferences, people):
    """Preferences under each person's key, with those given by judge ID found by it."""
    by_id = {p.judging.judge_id: p.key for p in people.values() if p.judging is not None}
    resolved = {}
    for key, values in preferences.items():
        if key and key[0] == "judge_id":
            key = by_id.get(key[1], key)
        resolved[tuple(key)] = {**resolved.get(tuple(key), {}), **values}
    return resolved


def preference_sheet(people, preferences=None):
    """One row per judge, for choosing preferences: their details, then a column per role."""
    from .people import judge_order

    preferences = resolve_preferences(preferences or {}, people)
    rows = []
    for person in judge_order(people)[0]:
        values = preferences.get(person.key, {})
        row = {"Name": person.label, "Club": person.club, JUDGE_ID: person.judging.judge_id,
               "Competes in": ", ".join(e.class_name for e in person.entries) or "",
               "Can judge": can_judge_summary(person.judging),
               "Availability": person.judging.availability or ""}
        for title, column in SHEET_COLUMNS.items():
            value = values.get(column)
            row[title] = (YES if value else "") if column == ALL_DAY else mark_text(value)
        rows.append(row)
    return pd.DataFrame(rows, columns=["Name", "Club", JUDGE_ID, "Competes in", "Can judge", "Availability",
                                       *SHEET_COLUMNS])


def can_judge_summary(profile):
    """A short list of what a judge can do: "CJP Advanced, DD Elite, Ex Advanced, HD, Marshal"."""
    from .levels import LEVEL_NAMES

    parts = [f"{short} {LEVEL_NAMES[level]}" for short, level in
             (("CJP", profile.chair), ("DD", profile.difficulty), ("Ex", profile.execution)) if level]
    parts += [name for name, yes in (("HD", profile.hd), ("Synchro", profile.synchro),
                                     ("Time of Flight", profile.time_of_flight), ("DMT", profile.dmt),
                                     ("Tumbling", profile.tum), ("Marshal", profile.marshal),
                                     ("Scorekeeper", profile.recorder)) if yes]
    return ", ".join(parts)


def write_preference_sheet(path_or_buffer, people, preferences=None):
    """The preferences sheet as an Excel file, with the tip at the top and a list of choices in each column."""
    sheet = preference_sheet(people, preferences)
    with pd.ExcelWriter(path_or_buffer, engine="xlsxwriter") as writer:
        sheet.to_excel(writer, sheet_name="Preferences", index=False, startrow=3)
        book, page = writer.book, writer.sheets["Preferences"]
        page.write(0, 0, "Judge Preferences", book.add_format({"bold": True, "font_size": 14}))
        page.write(1, 0, TIP, book.add_format({"italic": True}))
        first = sheet.columns.get_loc("Judging")
        all_day = sheet.columns.get_loc("All day")
        last_row = 3 + max(len(sheet), 1)
        page.data_validation(4, first, last_row, all_day - 1, {"validate": "list", "source": list(CHOICES.values())})
        page.data_validation(4, all_day, last_row, all_day, {"validate": "list", "source": [YES]})
        page.set_column(0, 1, 22)
        page.set_column(3, 5, 28)
        page.set_column(first, all_day, 16)
        page.freeze_panes(4, 2)
