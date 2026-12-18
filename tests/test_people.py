import pandas as pd
import pytest

from trampoline_scheduler.people import (
    JudgeProfile,
    build_people,
    people_table,
    person_key,
    split_synchro_names,
)
from trampoline_scheduler.settings import JudgingSettings, Settings


def competitor_rows(*rows):
    columns = ["ID", "Name", "Club", "ClassName", "Discipline", "Team", "Guest", "flight"]
    return pd.DataFrame(rows, columns=columns)


def judge_row(judge_id, name, club, **overrides):
    row = {
        "id": judge_id, "name": name, "club": club,
        "recorder": "Yes - Either", "marshal": "Yes",
        "judge_form": "Advanced / 3", "judge_difficulty": "Intermediate / 5", "judge_chair": "No",
        "judge_synchro": "No", "judge_hd": "Yes", "judge_time": "No",
        "judge_dmt": "No", "judge_tum": "No", "prefer_tri": None,
        "qual_tri": None, "qual_dmt": None, "qual_tum": None,
        "competition": "Sample", "judge_availability": "All weekend", "judge_notes": "N/A",
    }
    row.update(overrides)
    return row


def judges(*rows):
    return pd.DataFrame(list(rows))


def test_name_and_club_matching_ignores_case_and_spacing():
    assert person_key("  Áine  Byrne ", "dcu") == person_key("áine byrne", "DCU")


def test_synchro_names_are_split_on_ampersand():
    assert split_synchro_names("Ann Byrne &  Cara Dunne") == ["Ann Byrne", "Cara Dunne"]


def test_a_competitor_and_their_judge_entry_become_one_person():
    people, report = build_people(
        competitor_rows(
            (1, "Ann Byrne", "DCU", "Novice Women", "TRI", None, False, 1.0),
            (2, "Ann Byrne", "DCU", "DMT Level 2", "DMT", None, False, 1.0),
        ),
        judges(judge_row(10, "ann byrne", "DCU ")),
    )
    assert len(people) == 1
    ann = people[person_key("Ann Byrne", "DCU")]
    assert [e.discipline for e in ann.entries] == ["TRI", "DMT"]
    assert ann.entries[0].level == 1 and ann.entries[0].category == "Women"
    assert ann.judging.judge_id == 10
    assert report.is_clean


def test_both_synchro_partners_get_the_entry_with_each_other_as_partner():
    people, _ = build_people(
        competitor_rows((5, "Ann Byrne & Cara Dunne", "DCU", "Synchro Level 1", "TRS", None, False, 1.0)),
        judges(),
    )
    ann = people[person_key("Ann Byrne", "DCU")]
    cara = people[person_key("Cara Dunne", "DCU")]
    assert ann.entries[0].partner == "Cara Dunne"
    assert cara.entries[0].partner == "Ann Byrne"
    assert ann.entries[0].entry_id == cara.entries[0].entry_id == 5


def test_report_lists_unmatched_people_and_unknown_levels():
    _, report = build_people(
        competitor_rows(
            (1, "Ann Byrne", "DCU", "Novice Women", "TRI", None, False, 1.0),
            (3, "Dan Ryan", "UCD", "Disability (any category)", "TRI", None, False, 1.0),
        ),
        judges(judge_row(10, "Ann Byrne", "DCU"), judge_row(11, "Eve Walsh", "TCD")),
    )
    assert [n for n, _, _ in report.competitors_without_judging] == ["Dan Ryan"]
    assert [n for n, _, _ in report.judges_without_entries] == ["Eve Walsh"]
    assert [n for n, _, _ in report.unknown_levels] == ["Dan Ryan"]
    assert len(report.rows()) == 3


def test_two_competitors_with_one_name_and_club_are_linked_to_judges_by_level():
    people, report = build_people(
        competitor_rows(
            (1, "Ann Byrne", "DCU", "Novice Women", "TRI", None, False, 1.0),
            (2, "Ann Byrne", "DCU", "Elite Women", "TRI", None, False, 1.0),
        ),
        judges(judge_row(10, "Ann Byrne", "DCU", judge_form="Novice / 6", judge_difficulty="No"),
               judge_row(11, "Ann Byrne", "DCU", judge_form="Elite / 2")),
    )
    first, second = people[person_key("Ann Byrne", "DCU")], people[(*person_key("Ann Byrne", "DCU"), 2)]
    assert [e.class_name for e in first.entries] == ["Novice Women"]
    assert [e.class_name for e in second.entries] == ["Elite Women"]
    assert (first.judging.judge_id, second.judging.judge_id) == (10, 11)  # The Elite judge is the Elite gymnast.
    assert second.label == "Ann Byrne (2)"
    [(name, _, detail)] = report.same_name_and_club
    assert name == "Ann Byrne" and "linked by level" in detail


def test_with_the_same_level_the_first_in_each_file_go_together():
    people, report = build_people(
        competitor_rows((1, "Ann Byrne", "DCU", "Novice Women", "TRI", None, False, 1.0)),
        judges(judge_row(10, "Ann Byrne", "DCU"), judge_row(11, "Ann Byrne", "DCU")),
    )
    key = person_key("Ann Byrne", "DCU")
    assert people[key].judging.judge_id == 10
    assert people[(*key, 2)].judging.judge_id == 11 and not people[(*key, 2)].is_competing
    assert report.same_name_and_club


def test_the_organisers_can_change_who_is_who():
    rows = competitor_rows((1, "Ann Byrne", "DCU", "Novice Women", "TRI", None, False, 1.0),
                           (2, "Cara Dunne", "DCU", "Novice Women", "TRI", None, False, 1.0))
    key = person_key("Ann Byrne", "DCU")
    # A judge entered under another spelling is Cara, and Ann's judge entry isn't her.
    people, report = build_people(rows, judges(judge_row(10, "Ann Byrne", "DCU"), judge_row(11, "Kara Dunne", "DCU")),
                                  links={11: person_key("Cara Dunne", "DCU"), 10: None})
    assert people[person_key("Cara Dunne", "DCU")].judging.judge_id == 11
    assert people[key].judging is None
    assert people[(*key, 2)].judging.judge_id == 10 and not people[(*key, 2)].is_competing
    # A link to someone who isn't there is reported and matched as usual.
    people, report = build_people(rows, judges(judge_row(10, "Ann Byrne", "DCU")), links={10: ("nobody", "dcu")})
    assert people[key].judging.judge_id == 10 and report.links_not_used


def synchro(entry_id, names, level):
    return (entry_id, names, "DCU", f"Synchro Level {level}", "TRS", None, False, 1.0)


def test_a_synchro_gymnast_in_levels_more_than_one_apart_is_flagged_but_kept():
    people, report = build_people(
        competitor_rows(synchro(1, "Ann Byrne & Cara Dunne", 1), synchro(2, "Ann Byrne & Eve Walsh", 3)),
        judges(),
    )
    [(name, club, detail)] = report.synchro_levels_apart
    assert (name, club) == ("Ann Byrne", "DCU")
    assert "Synchro Level 1 and Synchro Level 3" in detail
    assert "Synchro gymnast in levels more than one apart" in [row["Issue"] for row in report.rows()]
    # Not blocked: both entries are kept.
    assert len(people[person_key("Ann Byrne", "DCU")].entries) == 2


@pytest.mark.parametrize("levels", [(1, 1), (1, 2), (3, 2)])
def test_a_synchro_gymnast_in_the_same_level_twice_or_one_apart_is_not_flagged(levels):
    _, report = build_people(
        competitor_rows(synchro(1, "Ann Byrne & Cara Dunne", levels[0]),
                        synchro(2, "Ann Byrne & Eve Walsh", levels[1])),
        judges(),
    )
    assert report.synchro_levels_apart == []


def test_report_suggests_a_close_unmatched_judge_in_the_same_club():
    _, report = build_people(
        competitor_rows((1, "Siobhan Kelly", "UCC", "Novice Women", "TRI", None, False, 1.0)),
        judges(judge_row(10, "Siobhán Kelly", "UCC"), judge_row(11, "Siobhan Kelley", "NUIG")),
    )
    assert report.competitors_without_judging == [
        ("Siobhan Kelly", "UCC", "Possible match: Siobhán Kelly"),
    ]


def profile(**overrides):
    return JudgeProfile.from_row(judge_row(1, "J", "C", **overrides))


def test_execution_judge_covers_their_level_and_below():
    judge = profile(judge_form="Advanced / 3")
    assert judge.can_judge("execution", "TRI", 4)
    assert judge.can_judge("execution", "TRI", 1)
    assert not judge.can_judge("execution", "TRI", 5)


def test_a_role_answered_no_cannot_be_assigned():
    assert not profile(judge_chair="No").can_judge("chair", "TRI", 1)


def test_dmt_and_tum_need_the_discipline_answered_yes():
    assert not profile(judge_dmt="No").can_judge("execution", "DMT", 1)
    assert profile(judge_dmt="Yes").can_judge("execution", "DMT", 1)
    assert profile(judge_tum="Yes").can_judge("difficulty", "TUM", 2)


@pytest.mark.parametrize("role", ["hd", "time_of_flight"])
def test_trampoline_only_roles_are_not_used_on_dmt_or_tum(role):
    judge = profile(judge_hd="Yes", judge_time="Yes", judge_dmt="Yes")
    assert judge.can_judge(role, "TRI", 6)
    assert judge.can_judge(role, "TRS", 1)
    assert not judge.can_judge(role, "DMT", 1)


def test_synchro_is_only_for_synchro_classes():
    judge = profile(judge_synchro="Yes")
    assert judge.can_judge("synchro", "TRS", 3)
    assert not judge.can_judge("synchro", "TRI", 1)


def test_recorder_and_marshal_work_in_every_discipline():
    judge = profile(recorder="Yes - Manual", marshal="No")
    assert all(judge.can_judge("recorder", d, 1) for d in ("TRI", "DMT", "TUM", "TRS"))
    assert not judge.can_judge("marshal", "TRI", 1)


@pytest.mark.parametrize("discipline, class_level, judge_form, allowed", [
    ("DMT", 3, "Intervanced / 4", True),
    ("DMT", 4, "Intervanced / 4", False),
    ("DMT", 6, "Uber / Pro-Elite / 1", True),
    ("TUM", 4, "Advanced / 3", True),
    ("TUM", 4, "Intervanced / 4", False),
])
def test_dmt_and_tum_class_levels_are_compared_with_the_judges_tri_level(
        discipline, class_level, judge_form, allowed):
    judge = profile(judge_form=judge_form, judge_dmt="Yes", judge_tum="Yes")
    assert judge.can_judge("execution", discipline, class_level) is allowed


@pytest.mark.parametrize("role, level", [("tea_maker", 1), ("execution", None), ("execution", 7)])
def test_unknown_role_or_level_is_an_error(role, level):
    with pytest.raises(ValueError):
        profile().can_judge(role, "TRI", level)


def disability_entry(settings=None):
    people, report = build_people(
        competitor_rows((3, "Dan Ryan", "UCD", "Disability (any category)", "TRI", None, False, 1.0)),
        judges(),
        settings,
    )
    return people[person_key("Dan Ryan", "UCD")].entries[0], report


def test_a_class_without_a_level_needs_an_advanced_judge_by_default():
    entry, report = disability_entry()
    assert entry.level is None
    assert entry.judge_level == 4
    assert profile(judge_form="Advanced / 3").can_judge("execution", "TRI", entry.judge_level)
    assert not profile(judge_form="Intervanced / 4").can_judge("execution", "TRI", entry.judge_level)
    assert "Judges need Advanced or above" in report.unknown_levels[0][2]


def test_settings_change_the_judge_level_a_class_needs():
    settings = Settings(judging=JudgingSettings(
        unlevelled_class_level=2,
        class_levels={"Disability (any category)": 5},
    ))
    entry, _ = disability_entry(settings)
    assert entry.judge_level == 5

    entry, _ = disability_entry(Settings(judging=JudgingSettings(unlevelled_class_level=2)))
    assert entry.judge_level == 2


def test_a_class_level_override_applies_to_classes_with_a_level_too():
    settings = Settings(judging=JudgingSettings(class_levels={"Tumbling Level 4": 6}))
    people, _ = build_people(
        competitor_rows((7, "Eve Walsh", "TCD", "Tumbling Level 4", "TUM", None, False, 1.0)),
        judges(),
        settings,
    )
    entry = people[person_key("Eve Walsh", "TCD")].entries[0]
    assert entry.level == 4 and entry.judge_level == 6


def test_people_table_has_one_row_per_person_with_columns_per_discipline():
    people, _ = build_people(
        competitor_rows(
            (1, "Ann Byrne", "DCU", "Novice Women", "TRI", None, False, 2.0),
            (5, "Ann Byrne & Cara Dunne", "DCU", "Synchro Level 1", "TRS", None, False, 1.0),
        ),
        judges(judge_row(10, "Ann Byrne", "DCU")),
    )
    table = people_table(people)
    ann = table[table["Name"] == "Ann Byrne"].iloc[0]
    assert len(table) == 2
    assert ann["ClassName TRI"] == "Novice Women" and ann["flight TRI"] == "2"
    assert ann["ClassName TRS"] == "Synchro Level 1" and ann["Synchro Pair"] == "Cara Dunne"
    assert ann["execution"] == 4 and ann["pref_judge_chair"] is None


@pytest.mark.parametrize("answer, manual, digital", [
    ("Yes - Either", True, True),
    ("Yes - Manual", True, False),
    ("Yes - Computer", False, True),
    ("Yes", True, True),
    ("No", False, False),
    (None, False, False),
])
def test_recorder_answers_give_manual_and_digital_scorekeepers(answer, manual, digital):
    profile = JudgeProfile.from_row(judge_row(1, "Ann Byrne", "DCU", recorder=answer))
    assert (profile.manual_scorekeeper, profile.digital_scorekeeper) == (manual, digital)
    assert profile.can_judge("manual_scorekeeper", "DMT", 1) == manual
    assert profile.can_judge("digital_scorekeeper", "TRI", 6) == digital


@pytest.mark.parametrize("answer, friday, saturday, sunday, clear", [
    ("All weekend", True, True, True, True),
    ("Saturday and Sunday", False, True, True, True),
    ("Saturday only", False, True, False, True),
    ("Friday only", True, False, False, True),
    (None, True, True, True, False),
    ("Not sure yet", True, True, True, False),
])
def test_availability_is_read_by_day(answer, friday, saturday, sunday, clear):
    profile = JudgeProfile.from_row(judge_row(1, "Ann Byrne", "DCU", judge_availability=answer))
    assert [profile.available_on(d) for d in ("Friday", "Saturday", "Sunday")] == [friday, saturday, sunday]
    assert profile.availability_is_clear == clear
