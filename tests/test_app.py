"""The app: the form, a run through it, and the page itself."""

import io
import zipfile

import pytest

from conftest import DATA_DIR, REPO_ROOT
from trampoline_scheduler.app import LOCAL_ONLY, _nearest
from trampoline_scheduler.pipeline import COMPETITORS_EXPORT, JUDGES_EXPORT
from trampoline_scheduler.settings import SettingsError, load_settings
from trampoline_scheduler.ui import default_weekdays, form_defaults, run_folder, run_uploads, settings_data_from_form, \
    settings_from_form

APP = REPO_ROOT / "trampoline_scheduler" / "app.py"


def test_the_form_starts_from_the_settings_file():
    form = form_defaults()
    settings = load_settings()
    assert [d["name"] for d in form["days"]] == settings.day_names
    assert form["trampolines"] == settings.venue.trampolines
    assert form["setdown_minutes"] == settings.timings.setdown_minutes


def test_the_unchanged_form_gives_the_settings_file():
    assert settings_from_form(form_defaults()) == load_settings()


def test_the_form_changes_only_what_it_shows():
    base = {"timings": {"setup_minutes": 45}, "judging": {"judge_breaks": False}}
    form = form_defaults(base) | {"trampolines": 2, "ultimates": [1, 3], "medal_ceremony_minutes": 45,
                                  "days": [{"name": "Friday", "start": "17:00", "end": "21:00",
                                            "has_break": False},
                                           {"name": "", "start": None, "end": None, "has_break": True}]}
    data = settings_data_from_form(form, base)
    assert data["timings"]["setup_minutes"] == 45  # Kept from the file.
    assert data["judging"]["judge_breaks"] is False
    assert data["venue"]["ultimates"] == [1]  # Trampoline 3 no longer exists.
    assert [d["name"] for d in data["days"]] == ["Friday"]  # The empty row is left out.
    assert settings_from_form(form, base).timings.medal_ceremony_minutes == 45
    assert base == {"timings": {"setup_minutes": 45}, "judging": {"judge_breaks": False}}  # Not changed.


TWO_DAYS = [{"name": "Saturday", "start": "09:00", "end": "18:00", "has_break": True},
            {"name": "Sunday", "start": "09:00", "end": "17:00", "has_break": True}]


def test_by_default_the_form_sets_down_only_after_the_last_day():
    settings = settings_from_form(form_defaults() | {"days": TWO_DAYS})
    assert [d.setdown for d in settings.days] == [False, False]


def test_the_form_can_set_down_between_days_for_less_time():
    job = {"kind": "full", "label": "Set-down", "when": "during", "minutes": 10}
    form = form_defaults() | {"days": [dict(TWO_DAYS[0], end_of_day=job), TWO_DAYS[1]]}
    saturday, sunday = settings_from_form(form).days
    assert saturday.setdown and saturday.setdown_minutes == 10
    assert not sunday.setdown  # The last day's set-down is [timings] setdown_minutes.


def test_the_form_takes_the_organisers_wording_and_timing_for_an_end_of_day_job():
    job = {"kind": "move", "label": "Move trampolines to hall 2", "when": "after", "minutes": 40}
    days = [dict(TWO_DAYS[0], end_of_day=job), dict(TWO_DAYS[1], setup="during", setup_minutes=120)]
    saturday, sunday = settings_from_form(form_defaults() | {"days": days}).days
    assert (saturday.setdown_kind, saturday.setdown_activity, saturday.setdown_when) == (
        "move", "Move trampolines to hall 2", "after")
    assert saturday.setdown_minutes is None  # Done after the day, so it takes no competition time.
    assert (sunday.setup, sunday.setup_minutes) == ("during", 120)


def test_the_form_reads_set_downs_between_days_from_the_settings_file():
    base = {"timings": {"setdown_minutes": 20},
            "days": [dict(TWO_DAYS[0], setdown=True, setdown_kind="partial"), dict(TWO_DAYS[1])]}
    saturday, sunday = form_defaults(base)["days"]
    assert saturday["end_of_day"] == {"kind": "partial", "label": "Partial set-down", "when": "during",
                                      "minutes": 20}
    assert sunday["end_of_day"] is None and sunday["setup"] == "during"


def test_the_form_gives_dates_from_the_first_day_s_date():
    days = [dict(TWO_DAYS[0], name="Friday"), dict(TWO_DAYS[1])]
    form = form_defaults() | {"days": days, "first_date": "2027-03-12", "days_not_consecutive": True}
    friday, sunday = settings_from_form(form).days
    assert (friday.date, sunday.date) == ("2027-03-12", "2027-03-14")


def test_days_that_are_not_consecutive_need_the_organisers_to_say_so():
    days = [dict(TWO_DAYS[0], name="Friday"), dict(TWO_DAYS[1])]
    with pytest.raises(SettingsError, match="not all consecutive"):
        settings_from_form(form_defaults() | {"days": days})
    assert settings_from_form(form_defaults() | {"days": days, "days_not_consecutive": True})


@pytest.mark.parametrize("count, expected", [
    (1, ["Saturday"]), (2, ["Saturday", "Sunday"]), (3, ["Friday", "Saturday", "Sunday"]),
    (4, ["Thursday", "Friday", "Saturday", "Sunday"]),
])
def test_the_usual_days_work_back_from_sunday(count, expected):
    assert default_weekdays(count) == expected


def test_the_form_keeps_what_the_settings_file_says_about_a_day():
    base = {"days": [dict(TWO_DAYS[0], break_start="12:30", classes=["Elite Men"])]}
    form = form_defaults(base)
    [saturday] = settings_from_form(form, base).days
    assert saturday.break_start == "12:30" and saturday.classes == ("Elite Men",)


def test_a_bad_time_on_the_form_is_a_clear_error():
    form = form_defaults() | {"days": [{"name": "Saturday", "start": "9am", "end": "18:00", "has_break": True}]}
    with pytest.raises(SettingsError, match="must be a time"):
        settings_from_form(form)


@pytest.mark.parametrize("value, low, high, expected", [(60, 30, 60, 60), (90, 30, 60, 60), (12, 15, 30, 15),
                                                        (22, 15, 30, 20)])
def test_slider_values_stay_in_range(value, low, high, expected):
    assert _nearest(value, low, high) == expected


def test_the_app_only_listens_on_this_computer_and_sends_no_statistics():
    assert LOCAL_ONLY["server.address"] == "localhost"
    assert LOCAL_ONLY["browser.gatherUsageStats"] == "false"


@pytest.fixture(scope="module")
def sample_outcome():
    return run_folder(DATA_DIR, COMPETITORS_EXPORT, JUDGES_EXPORT, load_settings())


def test_a_run_gives_every_file_and_the_headlines(sample_outcome, pipeline_result):
    assert {"competition_workbook", "judging_report", "match_report", "medals"} <= set(sample_outcome.files)
    names = zipfile.ZipFile(io.BytesIO(sample_outcome.zip_bytes())).namelist()
    assert "14_Competition_Workbook.xlsx" in names and len(names) == len(sample_outcome.files)
    assert sample_outcome.days == [("Saturday", "16:00", len(pipeline_result.judging.judges_on("Saturday")))]
    assert sample_outcome.medals["Total"] == 76
    assert sample_outcome.ceremony == "Saturday 16:30 - 17:00"
    assert any(issue == "Elites not on their own" for issue, _ in sample_outcome.checks)


def test_a_run_leaves_the_sample_folder_alone(tmp_path):
    before = sorted(p.name for p in DATA_DIR.iterdir())
    run_uploads((COMPETITORS_EXPORT, (DATA_DIR / COMPETITORS_EXPORT).read_bytes()),
                (JUDGES_EXPORT, (DATA_DIR / JUDGES_EXPORT).read_bytes()), load_settings())
    assert sorted(p.name for p in DATA_DIR.iterdir()) == before


def test_the_page_runs_with_the_sample_data():
    testing = pytest.importorskip("streamlit.testing.v1")
    app = testing.AppTest.from_file(str(APP), default_timeout=120)
    app.run()
    assert not app.exception
    assert app.title[0].value == "Trampoline Competition Scheduler"
    app.toggle[0].set_value(True).run()
    app.button[0].click().run()
    assert not app.exception
    assert not app.error, [e.value for e in app.error]
    assert "Done" in app.success[0].value
    assert [m.value for m in app.metric][-1] == "76"


def test_the_page_asks_for_both_files():
    testing = pytest.importorskip("streamlit.testing.v1")
    app = testing.AppTest.from_file(str(APP), default_timeout=60)
    app.run()
    app.button[0].click().run()
    assert "both the competitor list and the judge list" in app.error[0].value


def _page(timeout=60):
    testing = pytest.importorskip("streamlit.testing.v1")
    app = testing.AppTest.from_file(str(APP), default_timeout=timeout)
    app.run()
    return app


def _weekdays(app):
    return [box.value for box in app.selectbox if box.label.startswith("Day ")]


def test_the_page_suggests_the_usual_days_for_the_number_of_days():
    app = _page()
    assert _weekdays(app) == ["Saturday"]
    app.number_input[0].set_value(3).run()
    assert _weekdays(app) == ["Friday", "Saturday", "Sunday"]


def test_days_that_are_not_consecutive_need_ticking_and_ask_about_the_gap():
    app = _page()
    app.number_input[0].set_value(2).run()
    app.selectbox(key="weekday_2_any_0").set_value("Friday").run()
    assert "not all consecutive" in app.warning[0].value
    assert not any("Between Friday and Sunday" in m.value for m in app.markdown)
    app.toggle[0].set_value(True).run()
    app.button[0].click().run()
    assert "not all consecutive" in app.error[0].value  # Not ticked, so it doesn't run.

    [tick] = [c for c in app.checkbox if c.label == "Competition days are not all consecutive"]
    tick.check().run()
    assert any("Between Friday and Sunday" in m.value for m in app.markdown)
    # Set down after Friday, once competing is over, and set up on Sunday.
    app.selectbox(key="job_0_Friday").set_value("full").run()
    app.radio(key="job_when_0_Friday").set_value("after").run()
    assert app.radio(key="setup_1_Sunday_True").value == "during"


def test_a_first_date_fixes_the_first_day_and_dates_every_day():
    from datetime import date

    app = _page()
    app.number_input[0].set_value(2).run()
    app.date_input[0].set_value(date(2027, 3, 12)).run()  # A Friday.
    assert _weekdays(app) == ["Friday", "Saturday"]
    assert any("Friday 12 Mar 2027 · Saturday 13 Mar 2027" in c.value for c in app.caption)


def test_with_the_files_read_the_page_shows_the_judges_section():
    app = _page(timeout=120)
    app.toggle(key="use_sample").set_value(True).run()
    assert not app.exception, app.exception
    assert any(m.value.startswith("Read **") for m in app.markdown)
    labels = [e.label for e in app.expander]
    assert any(label.startswith("Who is who") for label in labels)
    assert "Judge preferences" in labels and "Judges available each day" in labels
    assert app.dataframe  # Judges available each day.


# ---------------------------------------------------------------------------
# Who is who, preferences and availability, as the page uses them
# ---------------------------------------------------------------------------

def _two_ann_byrnes():
    from test_people import competitor_rows, judge_row, judges

    competitors = competitor_rows((1, "Ann Byrne", "DCU", "Novice Women", "TRI", None, False, 1.0),
                                  (2, "Ann Byrne", "DCU", "Elite Women", "TRI", None, False, 1.0),
                                  (3, "Cara Dunne", "DCU", "Novice Women", "TRI", None, False, 1.0))
    judge_file = judges(judge_row(10, "Ann Byrne", "DCU", judge_form="Novice / 6", judge_difficulty="No"),
                        judge_row(11, "Ann Byrne", "DCU", judge_form="Elite / 2"),
                        judge_row(12, "Cara Dunn", "DCU", judge_availability="Friday only"))
    return competitors, judge_file


def test_the_who_is_who_table_flags_same_names_and_close_spellings_and_takes_changes():
    from trampoline_scheduler.people import person_key
    from trampoline_scheduler.ui import NOT_COMPETING, competitor_choices, links_from_table, links_of, \
        links_table, match_people

    frames = _two_ann_byrnes()
    settings = load_settings()
    people, report = match_people(frames, settings)
    table = links_table(people, report)
    assert list(table["Please check"]) == [True, True, True]  # Two Ann Byrnes, and Cara Dunn(e).
    # A to Z, then by club, then the one competing at a lower level first.
    assert list(table["Judge ID"]) == [10, 11, 12]
    assert list(table.set_index("Judge ID").loc[12, ["Same person as"]]) == [NOT_COMPETING]

    choices = competitor_choices(people)
    cara = next(label for label in choices if label.startswith("Cara Dunne"))
    table.loc[table["Judge ID"] == 12, "Same person as"] = cara
    links = links_from_table(table, choices, links_of(people))
    assert links == {12: person_key("Cara Dunne", "DCU")}  # Only the change is kept.
    people, _ = match_people(frames, settings, links)
    assert people[person_key("Cara Dunne", "DCU")].judging.judge_id == 12


def test_availability_is_checked_against_the_competition_days():
    from trampoline_scheduler.ui import availability_check, match_people, panels_at_once_need

    settings = load_settings()
    people, _ = match_people(_two_ann_byrnes(), settings)
    [saturday], notes = availability_check(people, settings)
    assert (saturday.day, saturday.available) == ("Saturday", 2)
    assert saturday.at_once == panels_at_once_need(settings) and saturday.short
    assert any("Friday only" in note and "isn't a competition day" in note for note in notes)


def test_the_form_can_fix_a_day_s_break_time():
    form = form_defaults() | {"days": [dict(TWO_DAYS[0], break_start="12:30")]}
    assert settings_from_form(form).days[0].break_start == "12:30"
    form = form_defaults({"days": [dict(TWO_DAYS[0], break_start="12:30")]}) | {
        "days": [dict(TWO_DAYS[0], break_start=None)]}
    assert settings_from_form(form, {"days": [dict(TWO_DAYS[0], break_start="12:30")]}).days[0].break_start is None


def test_a_day_not_in_the_settings_file_is_09_00_to_17_00():
    from trampoline_scheduler.ui import DAY_END, DAY_START

    assert (DAY_START, DAY_END) == ("09:00", "17:00")
    assert (form_defaults({})["days"][0]["start"], form_defaults({})["days"][0]["end"]) == ("09:00", "17:00")


def test_preferences_marked_in_the_app_are_saved_by_judge_id():
    from trampoline_scheduler.plan_file import plan_toml, read_plan
    from trampoline_scheduler.preferences import preference_sheet
    from trampoline_scheduler.ui import match_people, preferences_from_table

    people, _ = match_people(_two_ann_byrnes(), load_settings())
    table = preference_sheet(people)
    table.loc[table["Judge ID"] == 11, "Judging"] = "Last resort"
    preferences = preferences_from_table(table)
    assert preferences == {("judge_id", 11): {"pref_judging": "last_resort"}}
    text = plan_toml({}, people, preferences)
    assert 'name = "Ann Byrne"' in text and "judge_id = 11" in text
    assert read_plan(text)[1] == preferences


def test_a_class_can_be_fixed_after_a_run_and_the_timetable_made_again():
    from datetime import time

    app = _page(timeout=180)
    app.toggle(key="use_sample").set_value(True).run()
    app.button[0].click().run()
    assert not app.exception and "Done" in app.success[0].value
    app.selectbox(key="change_class").set_value("Novice Men").run()
    app.radio(key="change_Novice Men_timing").set_value("Exact time").run()
    app.time_input(key="change_Novice Men_start").set_value(time(14, 0)).run()
    next(b for b in app.button if b.label == "Keep this change").click().run()
    assert any("**Novice Men**: starts competing at 14:00" in m.value for m in app.markdown)
    next(b for b in app.button if b.label == "Make the timetable again").click().run()
    assert not app.exception, app.exception
    assert "Done" in app.success[0].value
    box = app.selectbox(key="change_class")
    labels = [o for o in box.options if o.startswith("Novice Men:")]
    assert labels and "competing 14:00" in labels[0]


def test_a_display_can_be_added_on_the_page_with_its_own_judges():
    app = _page(timeout=180)
    app.toggle(key="use_sample").set_value(True).run()
    app.toggle(key="display_on").set_value(True).run()
    clubs = app.multiselect(key="display_clubs")
    clubs.set_value(clubs.options[:4]).run()
    app.select_slider(key="display_setup").set_value(10).run()
    assert not app.exception, app.exception
    next(b for b in app.button if b.label == "Make the timetable").click().run()
    assert not app.exception, app.exception
    assert not app.error, [e.value for e in app.error]
    assert any(m.value.startswith("**Display:** Saturday") for m in app.markdown)
    roles = list(app.dataframe[-1].value["Role"])
    assert roles == ["Head judge", "Judge 1", "Judge 2"]


def test_judges_are_listed_a_to_z_and_ones_that_cant_be_told_apart_are_flagged():
    from test_people import competitor_rows, judge_row, judges
    from trampoline_scheduler.people import judge_order
    from trampoline_scheduler.ui import match_people, tie_warnings

    frames = (competitor_rows((1, "Zoe Ward", "DCU", "Novice Women", "TRI", None, False, 1.0)),
              judges(judge_row(20, "Zoe Ward", "DCU"), judge_row(21, "Amy Bell", "UCD", judge_form="Elite / 2"),
                     judge_row(22, "Amy Bell", "UCD"), judge_row(23, "Amy Bell", "TCD"),
                     judge_row(24, "Amy Bell", "UCD")))
    people, _ = match_people(frames, load_settings())
    ordered, ties = judge_order(people)
    # Amy Bell: TCD first, then the UCD who can judge less (22 and 24 tie), then the Elite judge, then Zoe.
    assert [p.judging.judge_id for p in ordered] == [23, 22, 24, 21, 20]
    assert [[p.judging.judge_id for p in same] for same in ties] == [[22, 24]]
    assert "judge IDs 22, 24" in tie_warnings(people)[0]


def test_the_form_can_turn_the_elite_walkout_off_or_lengthen_it():
    assert settings_from_form(form_defaults() | {"elite_walkout_minutes": 0}).timings.elite_walkout_minutes == 0
    assert settings_from_form(form_defaults() | {"elite_walkout_minutes": 15}).timings.elite_walkout_minutes == 15


def test_a_closed_competition_on_the_page_changes_the_medals_to_order():
    app = _page(timeout=180)
    app.toggle(key="use_sample").set_value(True).run()
    app.radio(key="competition_kind").set_value("closed").run()
    clubs = app.multiselect(key="closed_clubs")
    clubs.set_value(clubs.options[:3]).run()
    app.radio(key="ceremonies").set_value("closed").run()
    next(b for b in app.button if b.label == "Make the timetable").click().run()
    assert not app.exception, app.exception
    assert not app.error, [e.value for e in app.error]
    assert int([m.value for m in app.metric][-1]) < 76  # Fewer than the open competition's 76.
