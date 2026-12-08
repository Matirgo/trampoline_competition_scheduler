# trampoline_competition_scheduler
Repository for a trampoline gymnastics competition scheduler suitable for automatically organising universit-level competitions.

## Getting Started
Requires Python 3.15 and pandas 3.

```
python -m venv .venv
.venv\Scripts\activate            # Windows. On macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
```

Run the whole pipeline on the sample data. The output files are written to `data/created_files/`:

```
python -m trampoline_scheduler
```

Use `--data-dir`, `--competitors` and `--judges` to point it at another competition's TrampOnline exports, `--output-dir` to write somewhere else, `--settings` for another settings file, and `-v` for debug output. `trampoline_scheduler.ipynb` runs the same pipeline and shows the results.

### Competition Settings
Settings that change from year to year are in `config/competition.toml`. Each setting has a comment explaining it, and anything left out uses its default:
- `[[days]]`: each day's name, start and end time, an optional fixed break time, and any classes that must run that day.
- `[timings]`: set-up, general warm-up, break, warm-up after the break and set-down, and when the break may start.
- `[venue]`: the number of trampolines, which ones are Ultimates, and the number of DMT and tumbling panels.
- `[flights]`: flight sizes, whether small flights may be merged, minutes per competitor, warm-up per flight and the longest a flight may take.
- `[judging]`:
  - `goal`: fewest judges, or finish earliest
  - `judge_breaks`: give every judge a break
  - `unlevelled_class_level`: the judge level needed for classes with no level of their own, such as Disability. Defaults to Advanced.
- `[judging.class_levels]`: the judge level needed for a particular class, by its exact ClassName. Use it for a Disability class once it has been placed, or for any class that needs a different level from its name.
- `[judging.open_roles]`: whether Time of Flight, Marshal and Scorekeeper roles can be filled by anyone or only by those who signed up.
- `[judging.panels.<discipline>]`: how many of each role a panel needs, with changes for particular levels.

The rules behind these settings are in `docs/Scheduling_Rules.md`.

Levels are written as a name (`"Advanced"`) or a number (`4`), on the scale 1 Novice, 2 Intermediate, 3 Intervanced, 4 Advanced, 5 Elite, 6 Elite-Pro.

Run the tests:

```
pytest
```

### Project Layout
| Path | Purpose |
| --- | --- |
| `trampoline_scheduler/encoding.py` | Repairs broken accents in TrampOnline exports. |
| `trampoline_scheduler/load.py` | Reads the exports and sets column types. |
| `trampoline_scheduler/organise.py` | Sorts competitors by discipline, level, category, name and club. |
| `trampoline_scheduler/flights.py` | Splits classes into flights and records each competitor's flight. |
| `trampoline_scheduler/export.py` | Writes the formatted competitor workbook. |
| `trampoline_scheduler/levels.py` | Turns competitor and judge levels into one numeric scale. |
| `trampoline_scheduler/people.py` | One record per person, linking competition entries with judging details. |
| `trampoline_scheduler/settings.py` | Reads and checks `config/competition.toml`. |
| `trampoline_scheduler/judging_report.py` | The "do we have enough judges?" report. |
| `trampoline_scheduler/pipeline.py` | Runs every step in order. |
| `tests/` | Tests, including checks that the sample outputs don't change unexpectedly. |
| `docs/Scheduling_Plan.md` | The original plan for building judging panels and the schedule. |
| `docs/Scheduling_Rules.md` | The agreed rules for the timetable and judging panels. |

If a change is meant to alter an output file, regenerate it with `python -m trampoline_scheduler` and commit it with the change, or the output tests will fail.

## Current Version
### Capabilities
The current version of the programme is capable of doing the following operations.
- Import data from a TrampOnline-based .xls Excel file.
- Correctly encode any corrupted characters, such as names with special characters like accents (including all fadas), or the ampersand (&) symbol.
- Organise competitors by discipline (TRA, DMT, TUM, and TRS), level within the discipline, name, and club.
- Perform flight calculations based on the number of competitors in each level and category.
  - There is no functionality to merge multiple categories together just yet.
  - I.e. There are only eight competitors in the Novice level across both categoires, so Novice Men and Novice Women are combined.
- Export this organised list into a stylised .xlsx Excel format, with a box around every flight.
- Build one record per person, linking what they compete in with what they can judge, matched on name and club.
  - Synchro entries are split so both partners get the entry, with each other as partner.
  - Competitors with no judging entry, judges with no competition entry, duplicates, and classes with no level (Disability) are listed in a report for the organisers. A close name match in the same club is suggested where one exists.
  - Blank `pref_` columns are added for the organisers to mark judge preferences.
- Check whether a judge can take a given role on a given class (`JudgeProfile.can_judge`).
- Report whether there are enough judges (`09_Judging_Report.xlsx`). For every class and role, it shows how many judges are qualified, how many are one level below, and any shortages. It also lists what each judge can do, and anything to check, such as judges not available on any competition day.

### Next Major Steps
- **WIP - Matas:** Provide a full breakdown of what the programme can do, as well as future features to be implemented.
- **WIP - Matas:** Judges are now matched to competitors and can be checked against a class, but they are not yet assigned to panels.
  - DMT (Levels 1-6) and TUM (Levels 1-4) classes use their level number on the TRI scale. TrampOnline gives judges no DMT or TUM level, so a DMT Level 3 class needs a judge whose TRI level for the role is Intervanced or higher. Any class's level can be changed in `config/competition.toml`.
- **WIP - Matas:** Scheduling, following `docs/Scheduling_Rules.md`. The settings and the judges report are done. Still to do:
  - merging small flights
  - the timetable
  - assigning judges to panels
  - the competition workbook
- **Not started - Anyone:** Include a required medal counter!

#### Frontend and Backend
The application may work well with a frontend or a backend. Users may appreciate such a display as opposed to one that is run from the command line, or from an IDE. With this in mind, there are a variety of other tasks that may be done.
- **Not started - Anyone:** Front end design.
  - A sample designed may be mocked up for the website, be that coded up or done through Figma or another similar tool.
- **Not started - Anyone:** Back end functionality.
  - The current software is able to perform flight scheduling. Code can be added so that any valid .xls file can be uploaded and output should be returned to the user.

## Future
Future versions should include scheduling algorithms, error handling, and customisable inputs such as length per competitor/flight, number of available panels, etc, time constraints or blocked off sections of time, etc. Take into account medal requirements too.

## Known Issues
None at the moment.

### Fixed
- Flight boxes not fully surrounding a flight, and small categories (one or two competitors) getting no box at all. The box drawing stopped three rows before the end of the table.
- Fadas (ú, É, Í, Ú) and other special characters not being repaired. Broken characters are now decoded rather than looked up in a list, so every accent is covered.
- The notebook's Excel export failing on pandas 3.
- The pandas warning that its `xlrd` engine for .xls files is deprecated. The exports are now read with `calamine`.
