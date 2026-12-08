import pytest

from trampoline_scheduler.levels import judge_level, parse_class_name, parse_level_setting, yes_no


@pytest.mark.parametrize("value, level", [
    ("Uber / Pro-Elite / 1", 6),
    ("Elite / 2", 5),
    ("Advanced / 3", 4),
    ("Intervanced / 4", 3),
    ("Intermediate / 5", 2),
    ("Novice / 6", 1),
    ("No", None),
    (None, None),
    (float("nan"), None),
])
def test_judge_levels_use_the_competitor_scale(value, level):
    assert judge_level(value) == level


@pytest.mark.parametrize("discipline, class_name, expected", [
    ("TRI", "Novice Men", (1, "Men")),
    ("TRI", "Elite-Pro Women", (6, "Women")),
    ("TRI", "Disability (any category)", (None, None)),
    ("TRI", "Mystery Women", (None, None)),
    ("DMT", "DMT Level 1", (1, None)),
    ("DMT", "DMT Level 6", (6, None)),
    ("TUM", "Tumbling Level 1", (1, None)),
    ("TUM", "Tumbling Level 4", (4, None)),
    ("TRS", "Synchro Level 1", (1, None)),
    ("TRS", "Synchro Level 3", (3, None)),
    ("TRS", "Disability - any category (SYN)", (None, None)),
])
def test_class_names_split_into_level_and_category(discipline, class_name, expected):
    assert parse_class_name(discipline, class_name) == expected


@pytest.mark.parametrize("discipline, class_name", [
    ("DMT", "DMT Level 0"),
    ("DMT", "DMT Level 7"),
    ("TUM", "Tumbling Level 5"),
    ("TRS", "Synchro Level 4"),
])
def test_levels_outside_the_disciplines_range_have_no_level(discipline, class_name):
    assert parse_class_name(discipline, class_name) == (None, None)


@pytest.mark.parametrize("value, level", [("Advanced", 4), (" Elite-Pro ", 6), (1, 1), (6, 6)])
def test_level_settings_accept_names_and_numbers(value, level):
    assert parse_level_setting(value) == level


@pytest.mark.parametrize("value", ["Expert", 0, 7, True, 4.0, None])
def test_invalid_level_settings_are_rejected(value):
    with pytest.raises(ValueError):
        parse_level_setting(value)


@pytest.mark.parametrize("value, expected", [
    ("Yes", True), ("Yes - Either", True), ("yes - Manual", True),
    ("No", False), ("", False), (None, False), (float("nan"), False),
])
def test_yes_no(value, expected):
    assert yes_no(value) is expected
