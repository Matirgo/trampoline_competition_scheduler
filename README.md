# trampoline_competition_scheduler
Repository for a trampoline gymnastics competition scheduler suitable for automatically organising university-level competitions.

## Getting Started
Requires Python 3.15 and pandas 3. The app also needs Streamlit, which the `app` extra installs.

```
python -m venv .venv
.venv\Scripts\activate            # Windows. On macOS/Linux: source .venv/bin/activate
pip install -e ".[dev,app]"
```

### The App
The easiest way to use the scheduler is the app: a simple page in your browser. Double-click **`Start Scheduler.bat`**, or run:

```
python -m trampoline_scheduler.app
```

Your browser opens the page. Upload the two TrampOnline exports, check the days and panels, press **Make the timetable**, then download the competition workbook and the other files. Turn on **Try it with the sample data** to see it work without any files.

The form covers what usually changes between competitions: the days, the trampolines and Ultimates, the DMT and tumbling panels, the break, set-down and the medal ceremony. It asks whether the first day needs set-up, as it's sometimes done the day before. Later days only have set-up if the trampolines were set down the night before. With more than one day, it also asks whether the trampolines need setting down between days, and for how long. Under **More options** are the goal, the minutes per competitor and the warm-up. Everything else comes from `config/competition.toml`.

The app runs on your computer only. Nothing is sent to a third-party server:
- the page is only available on this computer (`localhost`)
- Streamlit's usage statistics are switched off
- uploaded files go into a temporary folder that is deleted straight after each run

Close the black command window to stop it.

### The Command Line
Run the whole pipeline on the sample data. The output files are written to `data/created_files/`:

```
python -m trampoline_scheduler
```

Use `--data-dir`, `--competitors` and `--judges` to point it at another competition's TrampOnline exports, `--output-dir` to write somewhere else, `--settings` for another settings file, `--preferences` for the organisers' judge preferences (default `data/judge_preferences.csv`, if it exists), and `-v` for debug output. `trampoline_scheduler.ipynb` runs the same pipeline and shows the results.

### Competition Settings
Settings that change from year to year are in `config/competition.toml`. Each setting has a comment explaining it, and anything left out uses its default:
- `[[days]]`: each day's name, start and end time, whether it has a break and an optional fixed break time, any classes that must run that day, whether the first day starts with set-up (`setup`, default true, or false when it's done the day before), and whether the trampolines are set down at the end of it before the next day (`setdown`, usually not needed), with how long that takes (`setdown_minutes`, 5 to 30).
- `[timings]`:
  - set-up, general warm-up, break and warm-up after the break
  - set-down at the end of the last day (`setdown_minutes`, default 15, 15 to 30)
  - when the break may start
  - the length of the Elite Walkout (`elite_walkout_minutes`, default 5, or 0 for none)
  - the length of the medal ceremony (`medal_ceremony_minutes`, default 30, 30 to 60)
- `[venue]`:
  - the number of trampolines and which ones are Ultimates
  - the number of DMT and tumbling panels
  - how many trampolines to use: all, a number, or the fewest that fit
  - whether to keep one free for free bouncing when there are 4 or more
- `[flights]`:
  - flight sizes
  - whether small flights may be merged, and which classes never are
  - the least and the preferred minutes per competitor
  - warm-up per flight. Elite and Elite-Pro warm up 5 minutes longer, up to 20.
  - the longest a flight may take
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
| `trampoline_scheduler/flight_groups.py` | Merges small flights into flight groups, each judged by one set of judges. |
| `trampoline_scheduler/eligibility.py` | Who could take a role on a panel. |
| `trampoline_scheduler/judging_report.py` | The "do we have enough judges?" report. |
| `trampoline_scheduler/timetable.py` | Places flight groups on panels and times for each day. |
| `trampoline_scheduler/judging.py` | Fills every judging panel, and reads organiser preferences. |
| `trampoline_scheduler/medals.py` | Counts the gold, silver and bronze medals each class needs. |
| `trampoline_scheduler/workbook.py` | Writes the competition workbook: Timetable, Judges, Competitors and Medals sheets. |
| `trampoline_scheduler/pipeline.py` | Runs every step in order. |
| `trampoline_scheduler/app.py` | The app: a simple page in the browser, run on this computer only. |
| `trampoline_scheduler/ui.py` | What the app does behind the page: the settings form and running uploaded files. |
| `Start Scheduler.bat` | Double-click to start the app on Windows. |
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
- Merge small flights (`10_Flights.csv`). Both genders of a level, or two adjacent levels, are merged when the merged flight stays within the flight cap and there are still enough qualified judges for it. For example, Advanced Men (3) and Advanced Women (4) become one flight of 7.
- Export this organised list into a stylised .xlsx Excel format, with a box around every flight.
- Build one record per person, linking what they compete in with what they can judge, matched on name and club.
  - Synchro entries are split so both partners get the entry, with each other as partner.
  - A synchro gymnast may be in the same level twice, with different partners, or in two levels next to each other. One in levels further apart, such as Levels 1 and 3, is flagged for the organisers to decide on, but still scheduled.
  - Competitors with no judging entry, judges with no competition entry, duplicates, and classes with no level (Disability) are listed in a report for the organisers. A close name match in the same club is suggested where one exists.
  - Blank `pref_` columns are added for the organisers to mark judge preferences.
- Check whether a judge can take a given role on a given class (`JudgeProfile.can_judge`).
- Build a timetable (`11_Timetable.csv`): every flight group on a panel and time, with set-up, warm-ups, the break, the Elite Walkout, set-down and the medal ceremony, following `docs/Scheduling_Rules.md`.
  - **As early as possible:** delays are common, so flights get the preferred time per competitor (default 2.5 minutes) and go as early in the day as they can. Spare time is left at the end of the day.
  - **As early as the judges allow:** a class only starts once there are enough qualified judges free to staff its panel alongside the panels already running. Otherwise it waits for a later slot, so panels aren't left with empty places.
  - **Elite Walkout:** on a day with Elite or Elite-Pro and a lunch break, every elite competitor walks out for 5 minutes straight after lunch. The first elite flight then warms up while the other panels do their warm-up after lunch.
  - **Elite warm-up:** Elite and Elite-Pro warm up 5 minutes longer than other flights, up to 20. For example, 15 minutes becomes 20.
  - **Elites at the end of the day:** ideally every other class finishes before lunch, so the elites compete on their own. If not, other classes run alongside them, and only as a last resort do other classes carry on after them. Anything other than the elites on their own is flagged at the top of the timetable.
  - **Synchro apart:** ideally synchro doesn't run at the same time as individual trampoline. When it has to, that is flagged.
  - **Set-up:** if the trampolines are put up the day before the competition, the organisers can leave out the first day's set-up. A later day only has set-up if the trampolines were set down the night before, so usually it starts with the general warm-up.
  - **Set-down between days:** usually the trampolines stay up overnight, so only the last day ends with set-down. If they need setting down between particular days, such as Saturday to Sunday, the organisers can say so and choose how long it takes, as it can be a smaller job.
  - **The end of the competition:** one medal ceremony for the whole competition, at the very end of the last day. Set-down comes first, and the ceremony ends at the day's end time. If competing finishes early, flights get a bit more time first, up to 3 minutes per competitor, but only if the judging is no worse. Any time still left is free bouncing for everyone before set-down.
  - **A class across the break:** a single flight never runs across the break, but if a class doesn't fit otherwise, its flights can be split around it. For example, flight 1 runs before lunch and flight 2 straight after, on the same panel with the same judges. This is noted at the top of the timetable.
  - **When a day doesn't fit:** the scheduler tries the preferred time per competitor, then less time, and only then, as a last resort, a competitor in two overlapping flights. They compete first in one and last in the other, so their own routines don't overlap. This is flagged, as are overlapping warm-ups. Anything that still can't fit is listed as *Not placed*.
- Fill every judging panel (`12_Judging_Panels.csv`), following `docs/Scheduling_Rules.md`, and list everyone judging each day for the paid lunches (`13_Judges.csv`). Organiser preferences are read from `data/judge_preferences.csv`.
- Count the medals to order (`15_Medals.csv`).
  - Each class gives gold, silver and bronze, or fewer if it has fewer than three entries.
  - Merged classes still each get their own medals. For example, four merged classes of three need 12 medals.
  - Guests don't count, and don't take a medal.
  - Every synchro place needs two medals, one for each gymnast.
  - The total is also shown when the scheduler runs.
- Write the competition workbook (`14_Competition_Workbook.xlsx`), styled like the timetables organisers already use: every panel has its own colour, used for its timetable column, its judging panels and its flights. It has four sheets:
  - **Timetable:** a grid of every panel through the day, with warm-ups in a lighter shade and competing in a darker one.
  - **Judges:** the paid-lunch count, anything to check, each day's panels by discipline with the roles across and each judge's name and club, and every judge's day.
  - **Competitors:** a card for every flight group with its flights and competitors in competing order, and everyone A to Z.
  - **Medals:** the medal ceremony's time, and the medals to order for each day and each class.
- Report whether there are enough judges (`09_Judging_Report.xlsx`). For every class and role, it shows how many judges are qualified, how many are one level below, and any shortages. It also lists what each judge can do, and anything to check, such as judges not available on any competition day.
- Run everything from a simple app on the organiser's own computer: upload the two exports, check the main settings, and download the results.

### Next Major Steps
- **Not started - Anyone:** Let the organisers decide when classes would run after the elites, or alongside them. Today the scheduler decides for itself. Qualified judges come first, so it will move a class next to or after the elites rather than use more judges below the level needed. Instead, the organisers should be asked whether they are happy with that, or would rather keep the elites on their own and accept the less qualified judges.
- **Not started - Anyone:** Let the organisers choose between longer flights and qualified judges on the last day. Today flights only get more time if the judging is no worse. In the sample it would be worse, so the spare time becomes free bouncing instead.
- **Not started - Anyone:** Test the scheduler against a real past competition, such as ISTO 2026, whose timetable was made by hand. Run it on that competition's TrampOnline exports and compare the finishing time, the number of judges, the places with a judge below the level needed, and any choices an organiser wouldn't make. This also shows whether the two last resorts are needed in practice.
- **Not started - Anyone:** Show the final judge assignment in the judges report (`09_Judging_Report.xlsx`). Today it only shows whether there are enough judges, before scheduling.
- **Not started - Anyone:** Explain idle panels. Some trampolines sit idle for a while because there aren't enough free judges, or to keep synchro apart from individual trampoline, rather than for lack of room. For example, in the sample Trampolines 1 and 3 are idle from 10:00 to 11:35 while synchro runs. A note on the timetable saying why would help organisers trust it.

#### Frontend and Backend
The application now has a simple app that runs on the organiser's own computer. Users may appreciate a fuller display still, as opposed to one that is run from the command line, or from an IDE. With this in mind, there are a variety of other tasks that may be done.
- **Not started - Anyone:** Front end design.
  - A sample designed may be mocked up for the website, be that coded up or done through Figma or another similar tool.
  - The app could show the timetable on the page, not only in the downloaded workbook.
- **Not started - Anyone:** Back end functionality.
  - A hosted version would mean uploading real people's names to a server, so it needs a privacy decision first. The app runs locally for this reason.

## Future
Future versions should include scheduling algorithms, error handling, and customisable inputs such as time constraints or blocked off sections of time, etc.

## Known Issues
None at the moment.

### Fixed
- Flight boxes not fully surrounding a flight, and small categories (one or two competitors) getting no box at all. The box drawing stopped three rows before the end of the table.
- Fadas (ú, É, Í, Ú) and other special characters not being repaired. Broken characters are now decoded rather than looked up in a list, so every accent is covered.
- The notebook's Excel export failing on pandas 3.
- The pandas warning that its `xlrd` engine for .xls files is deprecated. The exports are now read with `calamine`.
