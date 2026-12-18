"""Saving and loading a plan."""

import tomllib

import pytest

from test_flight_groups import entrants
from test_judging import judge
from test_people import competitor_rows, judges
from trampoline_scheduler.people import build_people, person_key
from trampoline_scheduler.plan_file import plan_toml, read_plan, to_toml
from trampoline_scheduler.settings import read_settings_data, settings_from_data
from trampoline_scheduler.ui import form_defaults, settings_data_from_form


def test_the_settings_file_survives_being_written_and_read_back():
    data = read_settings_data()
    assert tomllib.loads(to_toml(data)) == data


def test_awkward_keys_and_text_are_written_safely():
    data = {"judging": {"class_levels": {"Disability (any category)": "Intermediate"}},
            "days": [{"name": 'The "big" day', "classes": ["Elite Men", "Áine's class"], "has_break": False}],
            "flights": {"preferred_minutes_per_competitor": 2.5, "keep_separate": []}}
    assert tomllib.loads(to_toml(data)) == data


def test_a_saved_plan_loads_back_with_its_preferences_and_links():
    people, _ = build_people(competitor_rows(*entrants("Novice Men", 2)), judges(judge(0), judge(1)))
    form = form_defaults() | {"trampolines": 2, "ultimates": [1]}
    settings_data = settings_data_from_form(form)
    judge_0 = person_key("Judge 0", "Panel Club")
    text = plan_toml(settings_data, people, {judge_0: {"pref_judging": "never", "pref_all_day": True}},
                     {101: None, 100: (*person_key("Novice Men 1", "Club"), 2)})
    data, preferences, links = read_plan(text.encode())
    assert settings_from_data(data) == settings_from_data(settings_data)
    assert form_defaults(data)["trampolines"] == 2
    assert preferences == {("judge_id", 100): {"pref_judging": "never", "pref_all_day": True}}
    assert links == {101: None, 100: (*person_key("Novice Men 1", "Club"), 2)}


def test_a_file_that_isnt_a_plan_is_a_clear_error():
    with pytest.raises(ValueError, match="isn't a saved plan"):
        read_plan(b"this is = = not toml")


def test_fixed_classes_are_saved_with_the_plan():
    from trampoline_scheduler.settings import FixedClass
    from trampoline_scheduler.ui import fix_block

    blocks = [fix_block("Novice Men", start="10:30", time_is="warmup", panel="Trampoline 2"),
              fix_block("Elite Women", after="Novice Men", after_how="next")]
    data, _, _ = read_plan(plan_toml(settings_data_from_form(form_defaults() | {"fixed": blocks})))
    assert settings_from_data(data).fixed == (
        FixedClass("Novice Men", start="10:30", time_is="warmup", panel="Trampoline 2"),
        FixedClass("Elite Women", after="Novice Men", after_how="next"))
    assert form_defaults(data)["fixed"] == blocks
