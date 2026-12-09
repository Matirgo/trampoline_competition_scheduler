"""Split each class into flights and record every competitor's flight number."""

import logging

import pandas as pd

logger = logging.getLogger(__name__)

from .settings import FlightSettings

# Defaults, changed with [flights] in config/competition.toml.
# A class of up to this many competitors stays as one flight.
SINGLE_FLIGHT_LIMIT = FlightSettings.single_flight_limit

# Larger classes are split into flights of at most this many competitors.
MAX_FLIGHT_SIZE = FlightSettings.max_flight_size


def split_into_flights(df, max_flight_size=MAX_FLIGHT_SIZE, single_flight_limit=SINGLE_FLIGHT_LIMIT):
    """
    Split one class into flights of near-equal size.

    A class of up to `single_flight_limit` competitors is a single flight.
    Larger classes get the fewest flights of at most `max_flight_size`, with
    any extra competitors going one each to the earliest flights.

    `df` is a data frame or a list. Each flight is the same type.
    """
    rows = df.iloc if hasattr(df, "iloc") else df
    total = len(df)
    if total <= single_flight_limit:
        return [df.copy()]

    n_flights = (total - 1) // max_flight_size + 1
    base = total // n_flights
    extras = total % n_flights

    flights = []
    start = 0
    for i in range(n_flights):
        size = base + (1 if i < extras else 0)
        flights.append(rows[start:start + size].copy())
        start += size
    return flights


def split_with_settings(df, flight_settings=None):
    """split_into_flights using the [flights] settings."""
    flight_settings = flight_settings or FlightSettings()
    return split_into_flights(df, flight_settings.max_flight_size, flight_settings.single_flight_limit)


def extract_flight_map(discipline_df, flight_settings=None):
    """One row per competitor with their Name, ClassName and Flight number."""
    flight_map = []
    for class_name in discipline_df["ClassName"].drop_duplicates():
        group = discipline_df[discipline_df["ClassName"] == class_name].reset_index(drop=True)
        group.insert(0, "#", range(1, len(group) + 1))
        group = group[["#", "Name", "Club"]]

        for flight_num, flight_df in enumerate(split_with_settings(group, flight_settings), start=1):
            for name in flight_df["Name"]:
                flight_map.append({"Name": name.strip(), "ClassName": class_name, "Flight": flight_num})

    return pd.DataFrame(flight_map)


def assign_flights(df, by_discipline, flight_settings=None):
    """
    Fill the `flight` column of the organised data with each competitor's flight.

    Competitors are matched on Name and ClassName. Rows that the match
    duplicates are removed, and rows that share every detail except ID are
    logged so the organiser can check them.
    """
    combined_flights = pd.concat(
        [extract_flight_map(by_discipline[d], flight_settings) for d in ["TRI", "DMT", "TUM", "TRS"]],
        ignore_index=True,
    )

    df = df.copy()
    for frame in (df, combined_flights):
        frame["Name"] = frame["Name"].astype(str).str.strip()
        frame["ClassName"] = frame["ClassName"].astype(str).str.strip()

    combined_flights = combined_flights.rename(columns={"Flight": "flight_Assigned"})
    df = df.merge(combined_flights, on=["Name", "ClassName"], how="left")

    if "flight" not in df.columns:
        df["flight"] = None
    df["flight"] = df["flight_Assigned"].fillna(df["flight"])
    df = df.drop(columns=["flight_Assigned"])

    id_keys = ["ID", "Name", "Club", "ClassName", "Discipline"]
    removed = df[df.duplicated(subset=id_keys, keep="first")]
    if not removed.empty:
        logger.info("Removing %d duplicate rows created by the flight match.", len(removed))
    df = df.drop_duplicates(subset=id_keys, keep="first")

    same_details = df[df.duplicated(subset=["Name", "Club", "ClassName", "Discipline"], keep="first")]
    if not same_details.empty:
        logger.warning(
            "%d rows share Name, Club, ClassName and Discipline but have different IDs:\n%s",
            len(same_details), same_details.to_string(),
        )

    return df
