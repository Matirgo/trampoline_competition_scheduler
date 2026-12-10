"""The app: the form, a run through it, and the page itself."""

import io
import zipfile

import pytest

from conftest import DATA_DIR, REPO_ROOT
from trampoline_scheduler.app import LOCAL_ONLY, _nearest
from trampoline_scheduler.pipeline import COMPETITORS_EXPORT, JUDGES_EXPORT
from trampoline_scheduler.settings import SettingsError, load_settings
from trampoline_scheduler.ui import form_defaults, run_folder, run_uploads, settings_data_from_form, \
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
    form = form_defaults() | {"days": TWO_DAYS, "between_days": {"Saturday": 10}}
    saturday, sunday = settings_from_form(form).days
    assert saturday.setdown and saturday.setdown_minutes == 10
    assert not sunday.setdown  # The last day's set-down is [timings] setdown_minutes.


def test_the_form_reads_set_downs_between_days_from_the_settings_file():
    base = {"timings": {"setdown_minutes": 20},
            "days": [dict(TWO_DAYS[0], setdown=True), dict(TWO_DAYS[1])]}
    assert form_defaults(base)["between_days"] == {"Saturday": 20}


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
    assert sample_outcome.ceremony == "Saturday 17:30 - 18:00"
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
