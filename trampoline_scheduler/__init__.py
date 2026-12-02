"""
Trampoline competition scheduler.

Turns TrampOnline competitor and judge exports into an organised competitor
list with flights, and one record per person that links what they compete in
with what they can judge. Scheduling builds on these records.

Run the whole pipeline with:

    python -m trampoline_scheduler
"""

from .people import Entry, JudgeProfile, MatchReport, Person, build_people
from .settings import JudgingSettings, Settings, load_settings

__all__ = [
    "Entry", "JudgeProfile", "JudgingSettings", "MatchReport", "Person", "Settings",
    "build_people", "load_settings",
]
