"""
Competition settings that change from year to year, read from a TOML file.

The default file is config/competition.toml. Pass another file with
`python -m trampoline_scheduler --settings path/to/file.toml`.
"""

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .levels import TRI_LEVELS, parse_level_setting

DEFAULT_SETTINGS_FILE = Path(__file__).resolve().parent.parent / "config" / "competition.toml"


@dataclass(frozen=True)
class JudgingSettings:
    """Which judge level each class needs."""

    # Judge level needed for a class with no level of its own, such as Disability.
    unlevelled_class_level: int = TRI_LEVELS["Advanced"]

    # Judge level needed for particular classes, by exact ClassName. Overrides
    # the level worked out from the class name.
    class_levels: dict = field(default_factory=dict)

    def judge_level_needed(self, class_name, class_level):
        """The judge level a class needs, given the level parsed from its name (or None)."""
        override = self.class_levels.get(str(class_name).strip())
        if override is not None:
            return override
        return class_level if class_level is not None else self.unlevelled_class_level


@dataclass(frozen=True)
class Settings:
    judging: JudgingSettings = field(default_factory=JudgingSettings)


def load_settings(path=None):
    """
    Read settings from a TOML file.

    With no path, config/competition.toml is used if it exists, otherwise
    the defaults. Levels can be written as names ("Advanced") or numbers (4).
    """
    if path is None:
        if not DEFAULT_SETTINGS_FILE.exists():
            return Settings()
        path = DEFAULT_SETTINGS_FILE

    with open(path, "rb") as file:
        data = tomllib.load(file)

    judging = data.get("judging", {})
    defaults = JudgingSettings()
    return Settings(judging=JudgingSettings(
        unlevelled_class_level=parse_level_setting(
            judging.get("unlevelled_class_level", defaults.unlevelled_class_level)),
        class_levels={
            name.strip(): parse_level_setting(level)
            for name, level in judging.get("class_levels", {}).items()
        },
    ))
