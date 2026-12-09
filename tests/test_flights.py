import pandas as pd
import pytest

from trampoline_scheduler.flights import split_into_flights


def competitors(n):
    return pd.DataFrame({"Name": [f"Competitor {i}" for i in range(n)]})


@pytest.mark.parametrize("count", [0, 1, 12, 15])
def test_up_to_fifteen_competitors_is_one_flight(count):
    assert [len(f) for f in split_into_flights(competitors(count))] == [count]


@pytest.mark.parametrize("count, sizes", [
    (16, [8, 8]),
    (24, [12, 12]),
    (25, [9, 8, 8]),
    (37, [10, 9, 9, 9]),
])
def test_larger_classes_split_into_near_equal_flights(count, sizes):
    assert [len(f) for f in split_into_flights(competitors(count))] == sizes


def test_flights_keep_every_competitor_once_and_in_order():
    df = competitors(31)
    flights = split_into_flights(df)
    assert pd.concat(flights)["Name"].tolist() == df["Name"].tolist()


def test_flight_size_limits_can_be_changed():
    sizes = [len(f) for f in split_into_flights(competitors(10), max_flight_size=4, single_flight_limit=4)]
    assert sizes == [4, 3, 3]


def test_the_flight_settings_change_how_classes_are_split():
    from trampoline_scheduler.flights import split_with_settings
    from trampoline_scheduler.settings import FlightSettings

    sizes = [len(f) for f in split_with_settings(competitors(13), FlightSettings(single_flight_limit=12))]
    assert sizes == [7, 6]
    assert [len(f) for f in split_with_settings(competitors(13))] == [13]
