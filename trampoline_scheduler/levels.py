"""
Turn level text from both TrampOnline files into numbers that can be compared.

Competitor levels and judge levels use the same scale, lowest first:

    1 Novice, 2 Intermediate, 3 Intervanced, 4 Advanced, 5 Elite, 6 Elite-Pro

so a judge can judge a class when `judge_level >= class_level`.

DMT (Levels 1-6), TUM (Levels 1-4) and TRS (Levels 1-3) classes use their level
number on the same scale. TrampOnline gives judges no DMT or TUM level, so a
DMT Level 3 class needs a judge whose TRI level for the role is 3 (Intervanced)
or higher. The level needed for any class can be changed in
config/competition.toml.
"""

import re

import pandas as pd

TRI_LEVELS = {
    "Novice": 1,
    "Intermediate": 2,
    "Intervanced": 3,
    "Advanced": 4,
    "Elite": 5,
    "Elite-Pro": 6,
}
HIGHEST_TRI_LEVEL = max(TRI_LEVELS.values())
LEVEL_NAMES = {number: name for name, number in TRI_LEVELS.items()}

# Valid "Level N" numbers for each discipline without named levels.
LEVEL_RANGES = {
    "DMT": range(1, 7),
    "TUM": range(1, 5),
    "TRS": range(1, 4),
}

# Disability classes change from year to year, so they have no level here.
# The judge level they need is set in config/competition.toml.
DISABILITY_PREFIX = "Disability"


def judge_level(value):
    """
    Level a judge can judge up to, from TrampOnline's judge columns.

    TrampOnline numbers judge levels the other way round, from 1 (Uber /
    Pro-Elite) to 6 (Novice), so "Advanced / 3" becomes 4 on the shared scale.
    "No" or a blank cell means the judge can't do that role: None.
    """
    if pd.isna(value):
        return None
    match = re.search(r"/\s*(\d)\s*$", str(value))
    if not match:
        return None
    return HIGHEST_TRI_LEVEL + 1 - int(match.group(1))


def yes_no(value):
    """True for "Yes" and any "Yes - ..." answer, False for "No" or blank."""
    return isinstance(value, str) and value.strip().lower().startswith("yes")


def parse_class_name(discipline, class_name):
    """
    Split a ClassName into (level, category).

    TRI classes give a level from TRI_LEVELS and "Men" or "Women". DMT, TUM
    and TRS classes give the number in "Level N" and no category. Disability,
    a level outside LEVEL_RANGES, and any unrecognised class give
    (None, None) so they can be flagged.
    """
    text = str(class_name).strip()

    if text.startswith(DISABILITY_PREFIX):
        return None, None

    if discipline == "TRI":
        match = re.match(r"^(.*?)\s+(Men|Women)$", text)
        if match and match.group(1) in TRI_LEVELS:
            return TRI_LEVELS[match.group(1)], match.group(2)
        return None, None

    match = re.search(r"Level\s+(\d+)$", text)
    if not match:
        return None, None
    level = int(match.group(1))
    return (level, None) if level in LEVEL_RANGES.get(discipline, ()) else (None, None)


def parse_level_setting(value):
    """A level from the settings file, given as a name ("Advanced") or a number (4)."""
    if isinstance(value, bool):
        raise ValueError(f"Level must be a name or a number from 1 to 6, not {value!r}")
    if isinstance(value, int):
        if value in LEVEL_NAMES:
            return value
    elif isinstance(value, str) and value.strip() in TRI_LEVELS:
        return TRI_LEVELS[value.strip()]
    raise ValueError(
        f"Unknown level {value!r}. Use a number from 1 to 6 or one of: {', '.join(TRI_LEVELS)}"
    )
