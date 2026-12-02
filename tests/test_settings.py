import pytest

from trampoline_scheduler.settings import DEFAULT_SETTINGS_FILE, Settings, load_settings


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
