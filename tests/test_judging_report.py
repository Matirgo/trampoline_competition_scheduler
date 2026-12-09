"""The "do we have enough judges?" report."""

from openpyxl import load_workbook

from test_people import competitor_rows, judge_row, judges
from trampoline_scheduler.judging_report import (
    NO_SPARE, OK, SHORT, build_judging_report, flight_count, write_judging_report,
)
from trampoline_scheduler.people import build_people
from trampoline_scheduler.settings import (
    DaySettings, FlightSettings, JudgingSettings, Settings, VenueSettings,
)

ELITE_CHAIR = {"judge_chair": "Elite / 2"}  # Level 5 on the shared scale.


def report_for(competitors, judge_rows, settings=None):
    settings = settings or Settings()
    people, _ = build_people(competitors, judges(*judge_rows), settings)
    return build_judging_report(people, settings)


def count(report, class_name, role):
    return next(c for c in report.role_counts if class_name in c.needs.class_names and c.role == role)


def test_a_competitor_is_not_counted_for_their_own_class():
    report = report_for(
        competitor_rows(
            (1, "Ann Byrne", "DCU", "Elite Women", "TRI", None, False, 1),
            (2, "Cara Dunne", "UCD", "Novice Women", "TRI", None, False, 1),
        ),
        [judge_row(10, "Ann Byrne", "DCU", **ELITE_CHAIR), judge_row(11, "Ena Walsh", "UL", **ELITE_CHAIR)],
    )
    assert [p.name for p in count(report, "Elite Women", "cjp").qualified] == ["Ena Walsh"]
    assert [p.name for p in count(report, "Novice Women", "cjp").qualified] == ["Ann Byrne", "Ena Walsh"]


def test_status_and_judges_one_level_below():
    report = report_for(
        competitor_rows((1, "Cara Dunne", "UCD", "Elite-Pro Women", "TRI", None, False, 1)),
        [judge_row(10, "Ena Walsh", "UL", **ELITE_CHAIR), judge_row(11, "Orla Kane", "UL", judge_chair="No")],
    )
    cjp = count(report, "Elite-Pro Women", "cjp")
    assert cjp.status == SHORT
    assert cjp.qualified == []
    assert [p.name for p in cjp.one_level_below] == ["Ena Walsh"]
    assert cjp in report.shortages


def test_no_spare_and_ok():
    competitors = competitor_rows((1, "Cara Dunne", "UCD", "Elite Women", "TRI", None, False, 1))
    one = report_for(competitors, [judge_row(10, "Ena Walsh", "UL", **ELITE_CHAIR)])
    two = report_for(competitors, [judge_row(10, "Ena Walsh", "UL", **ELITE_CHAIR),
                                   judge_row(11, "Orla Kane", "UL", **ELITE_CHAIR)])
    assert count(one, "Elite Women", "cjp").status == NO_SPARE
    assert count(two, "Elite Women", "cjp").status == OK


def test_open_roles_set_to_anyone_count_every_judge():
    competitors = competitor_rows((1, "Cara Dunne", "UCD", "Novice Women", "TRI", None, False, 1))
    rows = [judge_row(10, "Ena Walsh", "UL", marshal="No"), judge_row(11, "Orla Kane", "UL", marshal="Yes")]
    signed_up = report_for(competitors, rows)
    anyone = report_for(competitors, rows, Settings(judging=JudgingSettings(
        open_roles={"time_of_flight": "anyone", "marshal": "anyone",
                    "manual_scorekeeper": "signed_up", "digital_scorekeeper": "signed_up"})))
    assert len(count(signed_up, "Novice Women", "marshal").qualified) == 1
    assert len(count(anyone, "Novice Women", "marshal").qualified) == 2


def test_judges_not_available_on_any_competition_day_are_left_out_and_reported():
    report = report_for(
        competitor_rows((1, "Cara Dunne", "UCD", "Novice Women", "TRI", None, False, 1)),
        [judge_row(10, "Ena Walsh", "UL", judge_availability="Sunday only")],
        Settings(days=(DaySettings(name="Saturday"),)),
    )
    assert count(report, "Novice Women", "marshal").qualified == []
    assert ("Not available on any competition day", "Ena Walsh", "UL",
            "Availability is 'Sunday only'") in report.checks


def test_missing_panels_for_a_discipline_are_reported():
    report = report_for(
        competitor_rows((1, "Cara Dunne", "UCD", "DMT Level 2", "DMT", None, False, 1)),
        [judge_row(10, "Ena Walsh", "UL")],
        Settings(venue=VenueSettings(dmt_panels=0)),
    )
    assert any(issue == "No DMT panel" for issue, *_ in report.checks)


def test_a_synchro_pair_is_one_entry_and_both_partners_are_left_out():
    report = report_for(
        competitor_rows((1, "Ann Byrne & Cara Dunne", "DCU", "Synchro Level 1", "TRS", None, False, 1)),
        [judge_row(10, "Ann Byrne", "DCU", judge_synchro="Yes"),
         judge_row(11, "Cara Dunne", "DCU", judge_synchro="Yes"),
         judge_row(12, "Ena Walsh", "UL", judge_synchro="Yes")],
    )
    desync = count(report, "Synchro Level 1", "desync")
    assert desync.needs.entry_count == 1
    assert desync.needed == 3
    assert [p.name for p in desync.qualified] == ["Ena Walsh"]
    assert count(report, "Synchro Level 1", "dd").needed == 2


def test_flight_count_uses_the_flight_settings():
    settings = FlightSettings()
    assert [flight_count(n, settings) for n in (1, 15, 16, 24, 25)] == [1, 1, 2, 2, 3]


def test_the_report_workbook_has_its_sheets_in_order(tmp_path):
    report = report_for(
        competitor_rows((1, "Cara Dunne", "UCD", "Novice Women", "TRI", None, False, 1)),
        [judge_row(10, "Ena Walsh", "UL")],
    )
    path = tmp_path / "report.xlsx"
    write_judging_report(path, report)
    assert load_workbook(path).sheetnames == ["Summary", "By Class", "Judges", "Checks"]


def test_class_names_in_the_settings_that_match_no_entry_are_reported():
    report = report_for(
        competitor_rows((1, "Cara Dunne", "UCD", "Novice Women", "TRI", None, False, 1)),
        [judge_row(10, "Ena Walsh", "UL")],
        Settings(flights=FlightSettings(keep_separate=("Novice Women", "Novise Men", "TRS")),
                 days=(DaySettings(name="Saturday", classes=("Elite Men",)),)),
    )
    found = [name for issue, name, *_ in report.checks if issue == "Class in the settings not found"]
    assert found == ["Novise Men", "Elite Men"]
