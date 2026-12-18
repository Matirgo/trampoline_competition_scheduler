import pytest

from trampoline_scheduler.settings import DEFAULT_SETTINGS_FILE, Settings, SettingsError, load_settings


def write(tmp_path, text):
    path = tmp_path / "competition.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_the_committed_settings_file_loads_with_advanced_for_unlevelled_classes():
    assert DEFAULT_SETTINGS_FILE.exists()
    settings = load_settings()
    assert settings.judging.unlevelled_class_level == 4
    assert settings.judging.class_levels == {}


def test_settings_file_values_are_read(tmp_path):
    settings = load_settings(write(tmp_path, """
[judging]
unlevelled_class_level = 2

[judging.class_levels]
"Disability (any category)" = "Elite"
"Tumbling Level 4" = 6
"""))
    assert settings.judging.unlevelled_class_level == 2
    assert settings.judging.class_levels == {"Disability (any category)": 5, "Tumbling Level 4": 6}


def test_missing_values_use_the_defaults(tmp_path):
    assert load_settings(write(tmp_path, "")) == Settings()


def test_an_invalid_level_in_the_file_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="Unknown level"):
        load_settings(write(tmp_path, '[judging]\nunlevelled_class_level = "Expert"\n'))


def test_default_panels_follow_the_rules():
    judging = Settings().judging
    assert judging.panel_for("TRI", 4) == {
        "cjp": 1, "dd": 1, "execution": 4, "hd": 2, "time_of_flight": 0, "desync": 0,
        "marshal": 1, "manual_scorekeeper": 1, "digital_scorekeeper": 1,
    }
    assert judging.panel_for("TRS", 1)["dd"] == 2
    assert judging.panel_for("TRS", 1)["desync"] == 3
    assert judging.panel_for("DMT", 3)["hd"] == 0
    assert judging.panel_for("TUM", 3) == judging.panel_for("DMT", 3)


def test_the_committed_settings_file_uses_the_default_panels():
    assert load_settings().judging.panels == Settings().judging.panels


def test_a_level_can_change_its_panel(tmp_path):
    settings = load_settings(write(tmp_path, """
[judging.panels.TRI.levels.Elite]
dd = 2

[judging.panels.DMT.levels."Level 6"]
execution = 5
"""))
    assert settings.judging.panel_for("TRI", 5)["dd"] == 2
    assert settings.judging.panel_for("TRI", 4)["dd"] == 1
    assert settings.judging.panel_for("TRI", None)["dd"] == 1
    assert settings.judging.panel_for("DMT", 6)["execution"] == 5


@pytest.mark.parametrize("text, message", [
    ("[judging.panels.TRS]\ndd = 1\n", "dd must be 2 for TRS"),
    ("[judging.panels.TRS]\ndesync = 5\n", "desync must be from 2 to 4"),
    ("[judging.panels.DMT]\nhd = 2\n", "hd must be 0 for DMT"),
    ("[judging.panels.TUM]\ntime_of_flight = 1\n", "time_of_flight must be 0"),
    ("[judging.panels.TRI]\nexecution = 7\n", "execution must be from 1 to 6"),
    ("[judging.panels.TRI.levels.Elite]\ndd = 3\n", "dd must be from 1 to 2"),
    ("[judging.panels.TRI]\njudges = 3\n", "unknown role"),
    ("[judging.panels.XYZ]\ncjp = 1\n", "Unknown discipline"),
    ('[judging.open_roles]\nmarshal = "everyone"\n', "must be \"anyone\" or \"signed_up\""),
    ('[judging.open_roles]\ncjp = "anyone"\n', "only time_of_flight"),
    ('[judging]\ngoal = "fastest"\n', "goal must be one of"),
    ('[flights]\nwarmup_minutes = 12\n', "multiple of 5"),
    ('[flights]\nmax_flight_size = 0\n', "at least 1"),
    ('[flights]\nsingle_flight_limit = 10\n', "can't be smaller than max_flight_size"),
    ('[timings]\nbreak_earliest = "12:03"\n', "5-minute mark"),
    ('[timings]\nbreak_earliest = "14:00"\n', "break_earliest must be before break_latest"),
    ('[timings]\nelite_walkout_minutes = 7\n', "multiple of 5"),
    ('[timings]\nsetdown_minutes = 0\n', "setdown_minutes must be between 5 and 180"),
    ('[timings]\nelite_walkout_minutes = 20\n', "0 for no walkout, or between 5 and 15"),
    ('[timings]\nsetdown_minutes = 185\n', "setdown_minutes must be between 5 and 180"),
    ('[timings]\nsetup_minutes = 0\n', "setup_minutes must be between 5 and 180"),
    ('[timings]\nsetup_minutes = 185\n', "setup_minutes must be between 5 and 180"),
    ('[timings]\nmedal_ceremony_minutes = 25\n', "medal_ceremony_minutes must be between 30 and 60"),
    ('[timings]\nmedal_ceremony_minutes = 65\n', "medal_ceremony_minutes must be between 30 and 60"),
    ('[[days]]\nname = "Saturday"\nstart = "18:00"\nend = "09:00"\n', "start must be before end"),
    ('[[days]]\nname = "Saturday"\nstart = "9am"\n', "must be a time"),
    ('[[days]]\nstart = "09:00"\n', "needs a name"),
    ('[[days]]\nname = "Saturday"\n[[days]]\nname = "saturday"\n', "different name"),
    ('[[days]]\nname = "Friday"\nstart = "18:00"\nend = "20:30"\n', "leaves no time to compete"),
    ('[venue]\ntrampolines = 2\nultimates = [3]\n', "ultimates must be trampoline numbers"),
])
def test_unusable_settings_are_errors(tmp_path, text, message):
    with pytest.raises(SettingsError, match=message):
        load_settings(write(tmp_path, text))


def test_set_down_is_15_minutes_and_the_medal_ceremony_30_unless_changed(tmp_path):
    defaults = load_settings(write(tmp_path, ""))
    assert (defaults.timings.setdown_minutes, defaults.timings.medal_ceremony_minutes) == (15, 30)
    changed = load_settings(write(tmp_path, "[timings]\nsetdown_minutes = 30\nmedal_ceremony_minutes = 60\n"))
    assert (changed.timings.setdown_minutes, changed.timings.medal_ceremony_minutes) == (30, 60)


def test_the_elite_walkout_is_five_minutes_unless_changed(tmp_path):
    assert load_settings().timings.elite_walkout_minutes == 5
    text = "[timings]\nelite_walkout_minutes = 0\n"
    assert load_settings(write(tmp_path, text)).timings.elite_walkout_minutes == 0


def test_days_are_read_in_order(tmp_path):
    settings = load_settings(write(tmp_path, """
[timings]
break_minutes = 0
after_break_warmup_minutes = 0

[[days]]
name = "Friday"
start = "17:00"
end = "21:00"

[[days]]
name = "Saturday"
start = "8:30"
end = "18:00"
break_start = "13:00"
classes = ["Elite Men", " Elite Women "]
"""))
    friday, saturday = settings.days
    assert settings.day_names == ["Friday", "Saturday"]
    assert friday.break_start is None
    assert saturday.start == "08:30"
    assert saturday.break_start == "13:00"
    assert saturday.classes == ("Elite Men", "Elite Women")


def test_venue_and_flight_settings_are_read(tmp_path):
    settings = load_settings(write(tmp_path, """
[venue]
trampolines = 4
ultimates = [4, 1]
dmt_panels = 1

[flights]
max_flight_size = 10
merge_small_flights = false
"""))
    assert settings.venue.trampolines == 4
    assert settings.venue.ultimates == (1, 4)
    assert settings.venue.dmt_panels == 1
    assert settings.venue.tumbling_panels == 0
    assert settings.flights.max_flight_size == 10
    assert settings.flights.single_flight_limit == 15
    assert settings.flights.merge_small_flights is False


def test_a_day_can_have_no_break(tmp_path):
    settings = load_settings(write(tmp_path, """
[[days]]
name = "Friday"
start = "18:00"
end = "20:30"
has_break = false
"""))
    friday, = settings.days
    assert friday.has_break is False
    with pytest.raises(SettingsError, match="leave out break_start"):
        load_settings(write(tmp_path, '[[days]]\nname = "Friday"\nhas_break = false\nbreak_start = "19:00"\n'))


def test_keep_separate_is_read(tmp_path):
    settings = load_settings(write(tmp_path, '[flights]\nkeep_separate = ["Elite-Pro Men", " TRS "]\n'))
    assert settings.flights.keep_separate == ("Elite-Pro Men", "TRS")
    with pytest.raises(SettingsError, match="keep_separate must be a list"):
        load_settings(write(tmp_path, '[flights]\nkeep_separate = "TRS"\n'))


def test_trampoline_use_and_preferred_time_are_read(tmp_path):
    settings = load_settings(write(tmp_path, """
[venue]
trampolines = 4
trampolines_to_use = 3
free_bouncing = false

[flights]
preferred_minutes_per_competitor = 3
"""))
    assert settings.venue.trampolines_to_use == 3
    assert settings.venue.free_bouncing is False
    assert settings.flights.preferred_minutes_per_competitor == 3.0
    assert Settings().venue.trampolines_to_use == "all"


@pytest.mark.parametrize("text, message", [
    ('[venue]\ntrampolines = 3\ntrampolines_to_use = 4\n', "trampolines_to_use must be"),
    ('[venue]\ntrampolines_to_use = "most"\n', "trampolines_to_use must be"),
    ('[flights]\npreferred_minutes_per_competitor = 1.5\n', "no smaller than minutes_per_competitor"),
])
def test_unusable_trampoline_and_time_settings_are_errors(tmp_path, text, message):
    with pytest.raises(SettingsError, match=message):
        load_settings(write(tmp_path, text))
