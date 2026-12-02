"""Sort competitors by discipline, level, category, name and club."""

import pandas as pd

# Order of individual trampoline (TRI) levels, lowest first.
TRI_LEVEL_ORDER = [
    "Novice", "Intermediate", "Intervanced", "Advanced", "Elite", "Elite-Pro",
    "Disability (any category)",
]

# Order of double-mini trampoline (DMT) levels.
DMT_LEVEL_ORDER = [f"DMT Level {n}" for n in range(1, 7)]

# Order of tumbling (TUM) levels.
TUM_LEVEL_ORDER = [f"Tumbling Level {n}" for n in range(1, 5)]

# Order of synchronised trampoline (TRS) levels.
TRS_LEVEL_ORDER = [
    "Lower Synchro", "Higher Synchro", "Synchro Level 1", "Synchro Level 2", "Synchro Level 3",
]

DISCIPLINES = ["TRI", "DMT", "TUM", "TRS"]


def _sort_by_level(df, discipline, level_order):
    """Competitors in one discipline, sorted by their ClassName level, then name and club."""
    subset = df[df["Discipline"] == discipline].copy()
    subset["_level"] = pd.Categorical(subset["ClassName"], categories=level_order, ordered=True)
    subset = subset.sort_values(by=["_level", "Name", "Club"]).reset_index(drop=True)
    return subset.drop(columns=["_level"])


def sort_trampoline(df):
    """TRI competitors sorted by level, then category (Men/Women), then name and club."""
    tri_df = df[df["Discipline"] == "TRI"].copy()
    tri_df[["_level", "_category"]] = tri_df["ClassName"].str.extract(r"^(.*?)\s+(Men|Women)$")
    tri_df["_level"] = pd.Categorical(tri_df["_level"], categories=TRI_LEVEL_ORDER, ordered=True)
    tri_df = tri_df.sort_values(by=["_level", "_category", "Name", "Club"]).reset_index(drop=True)
    return tri_df.drop(columns=["_level", "_category"])


def organise_by_discipline(df):
    """
    Sort every discipline into its level order.

    Returns the combined data frame (TRI, DMT, TUM, TRS, then anything else)
    and a dict of the sorted data frame for each discipline.
    """
    by_discipline = {
        "TRI": sort_trampoline(df),
        "DMT": _sort_by_level(df, "DMT", DMT_LEVEL_ORDER),
        "TUM": _sort_by_level(df, "TUM", TUM_LEVEL_ORDER),
        "TRS": _sort_by_level(df, "TRS", TRS_LEVEL_ORDER),
    }

    # Keep anyone in a discipline not listed above, so nobody is dropped.
    other_df = df[~df["Discipline"].isin(DISCIPLINES)]

    combined = pd.concat([*by_discipline.values(), other_df], ignore_index=True)
    combined = combined.drop_duplicates()
    for col in ["Name", "Club", "ClassName"]:
        combined[col] = combined[col].astype(str).str.strip()

    return combined, by_discipline
