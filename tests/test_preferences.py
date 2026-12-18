"""The organisers' judge preferences: Always choose first if possible, Prefer, Normal, Last resort or Never."""

import pandas as pd
import pytest

from test_flight_groups import entrants
from test_judging import judge, run, small_settings
from test_people import competitor_rows, judges
from trampoline_scheduler.people import build_people, person_key
from trampoline_scheduler.preferences import (
    ALWAYS, LAST_RESORT, NEVER, PREFER, load_preferences, mark_value, preference_sheet, resolve_preferences,
    row_values, write_preference_sheet,
)

JUDGE_0 = person_key("Judge 0", "Panel Club")


def judges_used(preferences, count=3):
    plan, _, _ = run(entrants("Novice Men", 5), [judge(n) for n in range(count)], small_settings(), preferences)
    return plan, {p.judge.name for p in plan.places if p.judge is not None}


@pytest.mark.parametrize("cell, value", [
    ("Always choose first if possible", ALWAYS), ("Prefer", PREFER), ("Normal", None), ("", None),
    ("Last resort", LAST_RESORT), ("never", NEVER),
    # Older sheets: P and X.
    ("P", PREFER), ("x", LAST_RESORT), ("1", PREFER), ("0", LAST_RESORT),
])
def test_the_choices_are_read_by_their_wording(cell, value):
    assert mark_value(cell) == value


def test_an_older_sheet_s_strongest_p_and_x_are_always_and_never():
    assert row_values({"Judging": "P", "Strength": 100}) == {"pref_judging": ALWAYS}
    assert row_values({"Judging": "X", "Strength": 100}) == {"pref_judging": NEVER}
    assert row_values({"Judging": "X", "Strength": 50}) == {"pref_judging": LAST_RESORT}


def test_never_under_judging_covers_every_role_even_leaving_a_place_empty():
    _, used = judges_used({JUDGE_0: {"pref_judging": NEVER}}, count=4)
    assert "Judge 0" not in used
    plan, used = judges_used({JUDGE_0: {"pref_judging": NEVER}})
    assert "Judge 0" not in used and len(plan.unfilled) == 1


def test_last_resort_is_still_used_when_there_is_nobody_else():
    plan, used = judges_used({JUDGE_0: {"pref_judging": LAST_RESORT}})
    assert "Judge 0" in used and not plan.unfilled
    assert any(p.note == "Marked last resort" for p in plan.places)


def test_last_resort_comes_after_a_judge_a_level_below():
    # Only Judge 0 is an Elite CJP, but is marked Last resort for CJP. Judge 3 is an Advanced CJP.
    elite = {"judge_chair": "Elite / 2", "judge_difficulty": "Elite / 2", "judge_form": "Elite / 2"}
    judge_rows_ = ([judge(0, **elite)] + [judge(n, **{**elite, "judge_chair": "No"}) for n in (1, 2)]
                   + [judge(3, judge_chair="Advanced / 3", judge_difficulty="No", judge_form="No")])
    for preferences, expected in (({}, "Judge 0"), ({JUDGE_0: {"pref_judge_chair": LAST_RESORT}}, "Judge 3")):
        plan, _, _ = run(entrants("Elite Men", 5), judge_rows_, small_settings(), preferences)
        assert next(p for p in plan.places if p.role == "cjp").judge.name == expected


def test_always_is_chosen_first_and_prefer_before_normal():
    for choice in (ALWAYS, PREFER):
        plan, _, _ = run(entrants("Novice Men", 5), [judge(n) for n in range(6)], small_settings(),
                         {person_key("Judge 5", "Panel Club"): {"pref_judging": choice}})
        assert "Judge 5" in {p.judge.name for p in plan.places}


def test_never_wins_over_prefer_for_the_same_place():
    _, used = judges_used({JUDGE_0: {"pref_judging": PREFER, "pref_judge_chair": NEVER,
                                     "pref_judge_difficulty": NEVER, "pref_judge_form": NEVER}}, count=4)
    assert "Judge 0" not in used


def test_the_preferences_sheet_round_trips_through_excel(tmp_path):
    people, _ = build_people(competitor_rows(*entrants("Novice Men", 2)), judges(judge(0), judge(1)))
    path = tmp_path / "prefs.xlsx"
    write_preference_sheet(path, people, {JUDGE_0: {"pref_judge_chair": ALWAYS, "pref_all_day": True}})
    frame = pd.read_excel(path, header=3, engine="openpyxl")
    assert list(frame["CJP"].fillna("")) == ["Always choose first if possible", ""]
    assert list(frame["All day"].fillna("")) == ["Yes", ""]
    # The sheet loads back as it is, title and all.
    assert resolve_preferences(load_preferences(path), people) == {JUDGE_0: {"pref_judge_chair": ALWAYS,
                                                                             "pref_all_day": True}}
    # The organisers choose Never for Judge 1 in Excel and send it back.
    frame["Judging"] = frame["Judging"].astype(object)
    frame.loc[1, "Judging"] = "Never"
    frame.to_excel(path, index=False)
    loaded = resolve_preferences(load_preferences(path), people)
    assert loaded[person_key("Judge 1", "Panel Club")] == {"pref_judging": NEVER}


def test_a_judge_id_tells_apart_two_judges_with_the_same_name_and_club():
    people, _ = build_people(competitor_rows(*entrants("Novice Men", 1)),
                             judges(judge(0, "Ann Byrne", "DCU"), judge(1, "Ann Byrne", "DCU")))
    sheet = preference_sheet(people)
    assert list(sheet["Name"]) == ["Ann Byrne", "Ann Byrne (2)"]
    resolved = resolve_preferences({("judge_id", 101): {"pref_judging": NEVER}}, people)
    assert resolved == {(*person_key("Ann Byrne", "DCU"), 2): {"pref_judging": NEVER}}
