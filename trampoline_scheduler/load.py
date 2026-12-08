"""Read TrampOnline exports and give the competitor data sensible types."""

import pandas as pd

from .encoding import fix_mojibake

# Every CSV in the pipeline is read with the same options.
CSV_READ_OPTIONS = {
    "keep_default_na": True,
    "delimiter": ",",
    "skipinitialspace": True,
    "encoding": "utf-8-sig",
}
CSV_ENCODING = "utf-8-sig"


def read_trampoline_export(path):
    """Read a TrampOnline .xls export and repair broken accents in every text column."""
    df = pd.read_excel(path, sheet_name="Sheet1", header=0, engine="calamine")
    for col in df.select_dtypes(include=["str"]).columns:
        df[col] = df[col].apply(fix_mojibake)
    return df


def read_csv(path):
    """Read a CSV written by an earlier step of the pipeline."""
    return pd.read_csv(path, **CSV_READ_OPTIONS)


def write_csv(df, path):
    """Write a CSV in the encoding every step of the pipeline expects."""
    df.to_csv(path, index=False, encoding=CSV_ENCODING)


def apply_competitor_types(df):
    """
    Convert competitor columns to the types described in Data_Breakdown.md.

    ID, StartOrder and flight keep the types pandas reads them as.
    """
    df = df.copy()
    df["Name"] = df["Name"].astype("string")
    df["Club"] = df["Club"].astype("category")
    df["ClassName"] = df["ClassName"].astype("category")
    df["Discipline"] = df["Discipline"].astype("category")
    df["Team"] = df["Team"].astype("string")
    df["Team_Category"] = df["Team_Category"].astype("category")
    df["Guest"] = df["Guest"].astype("boolean")
    df["photo_consent"] = df["photo_consent"].astype("boolean")
    return df


def duplicate_rows(df):
    """Rows that exactly repeat an earlier row. Empty when the data is clean."""
    return df[df.duplicated()]
