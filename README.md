# trampoline_competition_scheduler
A scheduler for trampoline gymnastics competitions, built for university-level competitions. It takes the two TrampOnline exports (the competitor list and the judge list) and plans the whole competition:

- **Flights:** each class is split into flights, and small flights are merged where the judges allow it.
- **Timetable:** every flight goes on a panel at a time, each day, with set-up, warm-ups, the lunch break, the Elite Walkout, an optional display, set-down and the medal ceremony.
- **Judging:** every judging panel is filled, the display gets its own judges, and everyone judging each day is listed for the paid lunches.
- **Medals:** the gold, silver and bronze medals to order are counted.
- **Workbook:** everything is written into one styled Excel workbook to hand out, plus a "do we have enough judges?" report and a list of things to check.

Organisers use it through a simple page in their browser, which runs on their own computer only. It can also be run from the command line.

## Contents
- [Getting Started](#getting-started)
- [Using the App](#using-the-app)
- [Using the Command Line](#using-the-command-line)
- [Competition Settings](#competition-settings)
- [What the Scheduler Does](#what-the-scheduler-does)
- [Output Files](#output-files)
- [How the Code Is Structured](#how-the-code-is-structured)
- [Every File in the Repository](#every-file-in-the-repository)
- [Development](#development)
- [Next Major Steps](#next-major-steps)
- [Known Issues](#known-issues)

## Getting Started
You need Python 3.15. The scheduler uses pandas 3, and the app also needs Streamlit, which the `app` extra installs.

```
python -m venv .venv
.venv\Scripts\activate            # Windows. On macOS/Linux: source .venv/bin/activate
pip install -e ".[dev,app]"
```

Then double-click **`Start Scheduler.bat`** (Windows), or run `python -m trampoline_scheduler.app`. Your browser opens the page. Turn on **Try it with the sample data** to see it work without any files of your own.

## Using the App
The page runs from top to bottom, in numbered sections. Everything has a default, so you only change what's different about your competition.

### Open a saved plan (optional)
At the very top. A plan saved earlier with **Save this plan** (see section 6) fills in the whole page again: the days, the display, the judge preferences, who is who, and any changes to the timetable. Use it to come back to a competition, or to start next year's from this year's.

### 1. TrampOnline Exports
Upload the **competitor list** and the **judge list**, the two `.xls` files TrampOnline exports. They're read as soon as both are added, so sections 3 to 5 can use them.

### 2. The Competition
**Days and dates**
- **Number of days:** 1 to 7 (default 1).
- **The day of the week for each day:** the usual days are suggested: Saturday for one day, Saturday and Sunday for two, Friday to Sunday for three, and so on back through the week.
- **First competition day (optional):** pick a date on the calendar, and every day's date is written in the workbook and the timetable file. The first day then follows that date's day of the week.
- **Consecutive days:** the days should follow on from each other, and Sunday to Monday counts. If they don't, the page warns you, and only carries on once you tick **Competition days are not all consecutive**. It then asks about each gap: does the equipment need setting down after the day before it, and setting up again for the day after it?

**Each day**
- **Hours:** the start and end time, 09:00 to 17:00 unless you change them. These include set-up and set-down.
- **Lunch break:** whether the day has one (turn it off for a Friday evening), and optionally a fixed **Break starts** time. Leave it empty to let the scheduler place the break.

**Set-up and set-down**, in a box for each day:
- **Set-up at the start of the day:** on the day (5 minutes to 3 hours), done before the day, or not needed because the trampolines are already up.
- **At the end of the day** (every day but the last): nothing (the usual), a full set-down, a partial set-down or moving the trampolines. You can write your own wording, choose whether it happens on the competition day or after competing is over, and say how long it takes (5 minutes to 3 hours).
- **Off the timetable:** jobs done before or after a day take no competition time, so they're shown as a note on the timetable.
- **The last day:** it always ends with the final set-down (5 minutes to 3 hours), then the medal ceremony.

**The venue and the day's shape**
- **Panels:** the number of trampolines, which ones are Ultimates, and the number of DMT and tumbling panels.
- **Times:** the length of the lunch break and of the medal ceremony.
- **Elite Walkout:** whether there is one, and how long it takes (5, 10 or 15 minutes). On a day with Elite or Elite-Pro and a lunch break, every elite competitor walks out straight after lunch.
- **More options:**
  - the goal (fewest judges, or finish earliest)
  - the minutes per competitor and the warm-up per flight
  - whether judges below the level needed may be used as a last resort, for CJP, DD and Execution. Untick it to use only judges at the level each class needs. A place nobody qualified can take is then left empty, and **Things to check** compares the two: empty places, judges below the level, people judging and each day's finishing time.

Everything not on the page comes from `config/competition.toml` (see [Competition Settings](#competition-settings)).

### 3. Judges
This section appears once both files are added.
Judges are listed A to Z by name, then by club, then whoever competes at a lower level, then whoever can judge less. Judges who are the same on all four can't be told apart, and are flagged.
- **Who is who:** the competitor list and the judge list don't share an ID, so the scheduler works out which judge is which competitor from their name and club. It matters because nobody can judge their own class, or judge while they're competing.
  - **Each row:** one person from the judge list. **Same person as** shows the competitor they are, or **Not competing**.
  - **Please check:** ticked where the scheduler had to guess, as a reminder to look at that row. That's two people with the same name and club (matched by level, highest with highest, and with the same level, first with first), or a judge whose name is spelled a little differently from a competitor in the same club.
  - **Fixing a row:** if a row is wrong, choose the right competitor under **Same person as**, or **Not competing**.
- **Judge preferences:** for any judge, choose how much you want them to judge:
  - **Always choose first if possible**
  - **Prefer:** chosen before judges with no preference
  - **Normal:** no preference, the same as leaving it blank
  - **Last resort:** only once every other way has been tried, even a judge a level below
  - **Never:** not even if it leaves a place empty

  Use the **Judging** column for every role, or a role's own column (CJP, DD, Execution, HD, Synchro, Time of Flight, Marshal, Scorekeeper, DMT, Tumbling). When several apply, Never wins, then Last resort, Always and Prefer. **Yes** under **All day** means someone is happy to judge all day with no break. You can also download the preferences sheet, choose from the list in each cell in Excel, and add it back. Older sheets with P and X still work.
- **Judges available each day:** the number of judges who can come each day, against the people needed to run every panel at once. It also lists judges whose availability is unclear or names no competition day, and class roles short of qualified judges.

### 4. Medals
- **Guests get medals too:** usually guests don't count and don't take a medal. Tick it to count them, so a class may need more medals.
- **Open or closed:** a fully open competition lets every club medal. In a closed competition, you choose the clubs in the closed category, and then the ceremonies:
  - **One per class, open:** every club can medal.
  - **One per class, closed:** only the closed clubs can medal. A class may need fewer medals.
  - **Two per class, one open and one closed:** the medals can double. You choose whether both ceremonies give medals, or only one, as the other may present something else instead.

### 5. Display
A 'Display' is an inter-club competition where clubs create gymnastics routines to music that combine elements of various other disciplines. The 'Display' is most commonly seen in the Irish Student Trampoline Open (ISTO) and other such large competitions. Turn on **There is a display** if there is one.
- **Clubs:** tick the clubs entering, at most one entry each. TrampOnline doesn't export display entries, so this is the only place they come from.
- **Day and start:** the day (default the last), and optionally when the display starts. Otherwise it goes at the end of the day, just before set-down.
- **Length:** a fixed length, or a length per club (5, 10 or 15 minutes each). Its warm-up, if any, is also fixed or per club.
- **Display set-up and set-down:** 0 to 60 minutes each.
- **The floor:** the display itself always takes the whole floor. For its set-up, warm-up and set-down, choose whether competing carries on, only free bouncing on the trampolines you pick, or nothing else.
- **Display judges:**
  - **How many:** you choose the number, head judge included.
  - **Picked or blank:** they can be picked for you, or the places left blank to fill in by hand.
  - **Head judge:** your choice, or the most experienced: whoever competes or judges at the highest level.
  - **Who is picked:** anyone in the judge file who's there that day. The panel is spread across clubs, levels, disciplines, men and women, and people who only judge. Nobody comes from a club in the display unless there's no other way, and that's flagged.
  - **Pick again:** gives a different varied panel.
  - **Separate panel:** the display panel doesn't count towards using as few judges as possible.

### 6. Make the Timetable
- **Make the timetable:** runs the scheduler. It takes a few seconds.
- **Save this plan:** downloads everything on the page as a `.toml` file, to open again later.
- **The results:** each day's finishing time and number of people judging (the paid lunches), the medal ceremony, the display and its judges, the medals to order, and **Things to check**: anything the scheduler had to compromise on.
- **Downloads:** the competition workbook, the judging report, the match report, or every file in one zip.

### 7. Change the Timetable
After a timetable is made, you can fix any class (or the merged flight it's in) where you want it, then make the timetable again:
- **What can be fixed:**
  - **Day:** the day it runs.
  - **When:** an exact time, or **No sooner than** and **No later than**. The time can mean when it starts competing or when it starts warming up.
  - **Panel:** the trampoline, DMT or tumbling panel it runs on.
  - **Runs after:** another class, either straight after it on the same trampoline, or any time once it finishes, on any trampoline.
- **Keeping changes:** press **Keep this change** for each class, then **Make the timetable again**.
- **How fixes are used:** fixed classes are placed first, and everything else is planned around them.
- **A fix that can't be kept:** for example a time in the lunch break, or a competitor needed elsewhere. The class goes at the nearest time that works, and it's flagged.
- **Saving:** changes are saved with the plan.

### Privacy
The app runs on your computer only, and nothing is sent to a third-party server:
- the page is only available on this computer (`localhost`)
- Streamlit's usage statistics are switched off
- uploaded files go into a temporary folder that's deleted straight after use

Close the black command window to stop the app.

## Using the Command Line
Run the whole pipeline on the sample data, writing every output file to `data/created_files/`:

```
python -m trampoline_scheduler
```

| Option | What it does |
| --- | --- |
| `--data-dir DIR` | The folder with the TrampOnline exports (default `data`). |
| `--competitors FILE`, `--judges FILE` | The two exports' file names in that folder. |
| `--output-dir DIR` | Where to write the outputs (default `DATA_DIR/created_files`). |
| `--settings FILE` | Another settings file, such as a plan saved from the app. |
| `--preferences FILE` | Judge preferences: the app's Excel preferences sheet, or a CSV (default `DATA_DIR/judge_preferences.csv` or `.xlsx`, if there is one). |
| `-v` | Show debug output. |

`trampoline_scheduler.ipynb` runs the same pipeline in a notebook and shows the results.

## Competition Settings
Settings that change from year to year live in **`config/competition.toml`**. Every setting has a comment explaining it, and anything left out uses its default. The app's form starts from this file, and a plan saved from the app has the same layout, so it works as a settings file too.

| Section | What it sets |
| --- | --- |
| `[[days]]` | One block per day, in order:<br>• its name, start and end, and whether it has a break, with an optional fixed `break_start`<br>• any `classes` that must run that day<br>• its set-up (`setup`: `"during"`, `"before"` or `"none"`, and `setup_minutes`, 5 to 180)<br>• any job at the end of it before the next day (`setdown = true`, with `setdown_kind` `"full"`, `"partial"` or `"move"`, `setdown_label`, `setdown_when` `"during"` or `"after"`, and `setdown_minutes`, 5 to 180) |
| `[competition]` | The first day's date (`first_date`, such as `"2027-03-13"`), and `days_not_consecutive = true` when there are gaps between the days. |
| `[display]` | Whether there's a display (`enabled`), its `clubs`, `day`, `start` and length (`minutes` or `minutes_per_club`), its warm-up, set-up and set-down, what else can happen during them (`*_floor`, `*_trampolines`), and its judges (`judges`, `judge_choice`, `head_judge`). |
| `[[fixed]]` | One block per fixed class: its `day`, an exact `start` or `not_before`/`not_after`, whether those times are when it starts competing or warming up (`time_is`), its `panel`, and a class it runs `after` (`after_how`: `"next"` or `"later"`). |
| `[medals]` | Whether guests get medals (`guests_get_medals`), an `"open"` or `"closed"` `competition` with its `closed_clubs`, the `ceremonies` (`"open"`, `"closed"` or `"both"`) and, with both, which give medals (`medals_for`). |
| `[timings]` | Set-up, the general warm-up, the break and the warm-up after it, when the break may start, the Elite Walkout (`elite_walkout_minutes`, 0 for none or 5 to 15, default 5), the final set-down (`setdown_minutes`, 5 to 180) and the medal ceremony (`medal_ceremony_minutes`, 30 to 60). |
| `[venue]` | The trampolines and which are Ultimates, the DMT and tumbling panels, how many trampolines to use (all, a number, or the fewest that fit), and whether to keep one free for free bouncing when there are 4 or more. |
| `[flights]` | Flight sizes, whether small flights may be merged and which classes never are, the least and the preferred minutes per competitor, the warm-up per flight (Elite and Elite-Pro warm up 5 minutes longer, up to 20), and the longest a flight may take. |
| `[judging]` | The `goal` (fewest judges, or finish earliest), whether every judge gets a break, when judges assemble, whether judges below the level needed may be used (`allow_below_level`, default true), and the judge level needed for classes with no level of their own, such as Disability (default Advanced). |
| `[judging.class_levels]` | The judge level needed for a particular class, by its exact ClassName. |
| `[judging.open_roles]` | Whether Time of Flight, Marshal and Scorekeeper places can be filled by anyone in the judge file, or only those who signed up. |
| `[judging.panels.<discipline>]` | How many of each role a panel needs, with changes for particular levels. |

Levels are written as a name (`"Advanced"`) or a number (`4`), on the scale 1 Novice, 2 Intermediate, 3 Intervanced, 4 Advanced, 5 Elite, 6 Elite-Pro. Times are `"HH:MM"`, and everything runs in 5-minute blocks.

A setting that can't be used is reported with a message saying what to change, both in the app and on the command line.

## What the Scheduler Does
This is a summary. Every rule, with the date it was agreed, is in **`docs/Scheduling_Rules.md`**.

**Reading the files**
- **Accents:** broken accents and symbols in the TrampOnline exports are repaired, including every fada and the ampersand.
- **Organising:** competitors are sorted by discipline (TRI, DMT, TUM and TRS), level, category, name and club, and each class is split into flights.

**Who is who**
- **One record per person:** each person's competition entries are linked with what they can judge, matched on name and club. Synchro entries are split so both partners get the entry.
- **Same name and club:** a name and club entered twice in one discipline is taken as two people. People sharing a name and club are linked to judges by level, and flagged. The organisers can change any link.
- **The match report:** lists anything to check: competitors with no judging entry (with a close spelling suggested where there is one), judges with no competition entry, classes with no level such as Disability, and synchro gymnasts in levels more than one apart.

**Flights and judges**
- **Merging:** small flights are merged into flight groups when the merged flight stays within the flight cap and there are still enough qualified judges. Merges are either both genders of a level, or two adjacent levels. For example, Advanced Men (3) and Advanced Women (4) become one flight of 7.
- **Each flight group:** is judged by the same judges throughout.
- **Enough judges:** the judging report shows, for every class and role, how many judges are qualified and how many are one level below, before anything is scheduled.

**The timetable**
- **Day structure:** set-up, the general warm-up, flights, the lunch break, the Elite Walkout, the warm-up after lunch, an optional display, set-down and, at the end of the competition, the medal ceremony.
- **Early, with spare time at the end:** flights get the preferred time per competitor (default 2.5 minutes) and go as early as the judges allow. Spare time is left at the end of the day for delays.
- **Elites:** after lunch, every Elite and Elite-Pro competitor walks out (if the organisers choose a walkout), then the elites ideally compete on their own at the end of the day. Their warm-up is 5 minutes longer.
- **Elites only after lunch:** if only the elites compete after lunch, nobody else needs the warm-up after the break. Every trampoline at least one away from the elites is open for free bouncing. For example, with the elites on trampoline 1, trampoline 2 stays closed and the rest are open.
- **Synchro:** ideally synchro doesn't run at the same time as individual trampoline.
- **The last day:** the ceremony ends at the day's end time. Flights may get a little more time if the judging is no worse, and any time left over is free bouncing.
- **When a day doesn't fit:** first less time per competitor, or a class's flights split around the break. Then, as a last resort, a competitor in two overlapping flights, competing first in one and last in the other. Each is flagged.
- **Organiser fixes:** fixed classes keep their day, time, panel or place in the order where they can, and go to the nearest time that works where they can't.

**Judging panels**
- **Who fills each place:** every place is filled by an available, qualified judge who isn't competing then and isn't in the class.
- **Order of filling:** CJPs are kept qualified first, then DDs, Execution and HD.
- **Preferences:** the organisers' P and X marks come first, at the strength they chose.
- **The goal:** with "fewest judges", people already judging that day are reused.
- **Breaks:** everyone busy for 2 hours or more gets a break where possible.
- **Last resorts:** only when there truly aren't enough judges, a judge one level below, flagged.
- **Front-loading:** competitors who judge later that day go first in their flight.
- **Display judges:** chosen separately, as described in [5. Display](#5-display).
- **Judges below the level needed:** allowed as a last resort, unless the organisers rule them out.

**Medals**
- **Per class:** at most one gold, silver and bronze, or fewer with fewer than three entries. Merged classes still give their own medals.
- **Guests:** don't count, and don't take a medal, unless the organisers choose to give guests medals. A synchro pair with a guest in it counts as a guest.
- **Closed competitions:** only the closed clubs can medal in the closed results. With two ceremonies per class, each gives its own medals if chosen, so the count can double.
- **Synchro:** needs two medals per place.

## Output Files
Every output is numbered in the order it's made. On the command line they're written to `data/created_files/`, and in the app they're downloaded. The sample's outputs are committed, so you can open them without running anything.

| File | What's in it |
| --- | --- |
| `01_TrampOnline_Sample_Competitors.csv` | The competitor export, with broken accents repaired. |
| `02_TrampOnline_Sample_Judges.csv` | The judge export, with broken accents repaired. |
| `03_Updated_Sample_TrampOnline_Data.csv` | The competitors, with sensible column types. |
| `04_Organised_Sample_TrampOnline_Data.csv` | The competitors sorted by discipline, level, category, name and club. |
| `05_Grouped_Competitors_by_Discipline.xlsx` | The formatted competitor list: one sheet per discipline, with a box around every flight. |
| `06_Organised_Sample_TrampOnline_Data_with_Flights.csv` | Every competitor's flight number. |
| `07_People.csv` | One row per person: what they compete in, what they can judge, and blank `pref_` columns for preferences. |
| `08_Match_Report.csv` | Anything from matching the two files that needs checking. |
| `09_Judging_Report.xlsx` | "Do we have enough judges?", written before scheduling. Sheets: Summary, By Class, Judges and Checks. |
| `10_Flights.csv` | Every flight, with merged classes, its entries in competing order and the judge level it needs. |
| `11_Timetable.csv` | One row per activity: every flight's warm-up and competing time on its panel, and everything across the panels, such as the break, the display and the ceremony. |
| `12_Judging_Panels.csv` | One row per judging place: the panel, the flight group, the times, the role, the judge and any note. |
| `13_Judges.csv` | One row per judge per day: what they judge and whether they get a break. A day's rows are its paid lunches. |
| `14_Competition_Workbook.xlsx` | The workbook to hand out (see below). |
| `15_Medals.csv` | One row per class: the gold, silver and bronze medals it needs. |
| `16_Display_Judges.csv` | The display's judges, when there's a display. |

**The competition workbook** (`14_Competition_Workbook.xlsx`) is styled like the timetables organisers already use. Every panel has its own colour, used for its timetable column, its judging panels and its flights. Headings are capitalised, in UK English. It has seven sheets, plus one timetable sheet per day when the competition runs over two or more days:
- **Timetable:** each day, with its date, as a grid of panels across and 5-minute rows down.
  - **Flights:** each flight's warm-up (lighter) and competing time (darker) on its panel.
  - **Across the panels:** set-up, warm-ups, the lunch break, the Elite Walkout, the display (with its clubs), set-down and the medal ceremony.
  - **Notes and shading:** free bouncing is shaded, jobs outside competition time are notes, and **Things to Check** is at the top.
- **Timetable - Saturday, Timetable - Sunday...:** with two or more days, each day also has its own sheet, the same as the full timetable but with only that day and its things to check. Excel can only pin one set of rows per sheet, so these sheets pin their panel headings while you scroll, and the full timetable doesn't. A one-day timetable is pinned.
- **Judges:** the paid-lunch count, things to check, each day's panels by discipline with every judge's name and club, and the display's judges.
- **Judges' Days:** every judge's day: their panels, minutes, whether they get a break, and what they compete in.
- **Running Order:** each day's panels side by side, one column per panel, with its flight groups in the order they run and their competitors in competing order.
- **Classes:** every class from the lowest level to the highest, each with its day, panel, times and competitors, so competitors can find themselves.
- **Competitors A to Z:** everyone A to Z, with their day, warm-up, competing time, place in the order, class and panel.
- **Medals:** when the medal ceremony is, how medals are awarded, and the medals to order for each day and each class.

## How the Code Is Structured
The scheduler is a Python package, `trampoline_scheduler/`. `pipeline.py` runs the steps in order. Each step reads the previous step's output, so every numbered file can be opened and checked on its own:

```
TrampOnline exports (.xls)
  │  load.py, encoding.py ............ 01, 02   read the files, repair accents
  │  load.py ......................... 03       column types
  │  organise.py ..................... 04       sort competitors
  │  export.py ....................... 05       formatted competitor list
  │  flights.py ...................... 06       split classes into flights
  │  people.py ....................... 07, 08   one record per person, match report
  │  flight_groups.py, judging_report  09, 10   merge small flights, "enough judges?"
  │  timetable.py .................... 11       place every flight on a panel and time
  │  judging.py, preferences.py ...... 12, 13   fill every judging panel
  │  medals.py ....................... 15       count medals
  │  display.py ...................... 16       the display's judges
  └  workbook.py ..................... 14       the competition workbook
```

Every step uses `settings.py`, which reads and checks `config/competition.toml`, or the settings the app builds from its form. `levels.py` and `eligibility.py` are shared helpers: one puts every level on one scale, and the other says who could take a role.

The app sits on top of the pipeline:
- **`app.py`** draws the page.
- **`ui.py`** does the work behind it: it reads the uploads, turns the form into settings, builds the who-is-who and preferences tables, checks availability and runs the pipeline.
- **`plan_file.py`** saves and opens plans.

**How the timetable is chosen.** For each day, `timetable.py` makes many candidate timetables and keeps the best. They vary the number of trampolines, the time per competitor, the order classes are placed in, where the break goes, and whether to split a class around the break or keep synchro apart. Each candidate places one class at a time at the earliest time it fits, and only where the judges free then could staff it. Candidates are compared on:
- the finishing time
- the elites, the last resorts and synchro
- the organisers' fixes
- with judges known, how well the panels can be filled, using `judging.py`

## Every File in the Repository

### The package: `trampoline_scheduler/`
| File | What it does |
| --- | --- |
| `__init__.py` | Marks the folder as a package. |
| `__main__.py` | The command line: `python -m trampoline_scheduler` and its options. |
| `encoding.py` | Repairs broken accents (mojibake) in TrampOnline exports. Each broken sequence is turned back into bytes and decoded again, so every accent is covered. |
| `load.py` | Reads the `.xls` exports, writes and reads the numbered CSV files, and gives the competitor columns sensible types. |
| `organise.py` | Sorts competitors by discipline, level, category, name and club (file 04). |
| `export.py` | Writes the formatted competitor list, one sheet per discipline, with a box around every flight (file 05). |
| `flights.py` | Splits each class into flights and records every competitor's flight (file 06). |
| `levels.py` | Turns level text from both files ("Advanced Women", "Advanced / 3", "DMT Level 2") into one scale from 1 Novice to 6 Elite-Pro. |
| `people.py` | One record per person, linking competition entries with judging details. Handles people sharing a name and club, the organisers' links, the A to Z order judges are listed in, and the match report (files 07, 08). It also says what each judge can judge. |
| `settings.py` | Reads and checks every setting: days and dates, set-up and set-down, timings, the venue, flights, judging, fixed classes and the display. Most of the timing rules shared by other modules live here too. |
| `eligibility.py` | Who could take a role on a panel, used by flight merging, the judging report and the timetable. |
| `flight_groups.py` | Merges small flights into flight groups, each judged by one set of judges, and works out each group's panel (file 10). |
| `judging_report.py` | The "do we have enough judges?" report (file 09). |
| `timetable.py` | Places every flight group on a panel and time, day by day. It also covers the break, the Elite Walkout, the display, fixed classes, the last resorts, and the notes on what to check (file 11). |
| `judging.py` | Fills every judging place, follows the organisers' preferences, gives judges breaks, and lists everyone judging each day (files 12, 13). It also rates candidate timetables on how well their panels can be filled. |
| `preferences.py` | The organisers' judge preferences (Always first, Prefer, Normal, Last resort, Never): reading them from a CSV or Excel sheet, and writing the preferences sheet. |
| `display.py` | Chooses the display's judges: the head judge, then a varied panel (file 16). |
| `medals.py` | Counts the medals each class needs, with guests and open or closed ceremonies (file 15). |
| `workbook.py` | Writes the competition workbook: the Timetable, Judges, Judges' Days, Running Order, Classes, Competitors A to Z and Medals sheets (file 14). |
| `pipeline.py` | Runs every step in order and names the output files. `read_files` runs just the first steps, which the app uses to read uploads straight away. With judges below the level needed ruled out, it also plans the competition with them allowed, for the comparison in Things to Check. |
| `plan_file.py` | Saves the app's whole page as a `.toml` plan, with preferences and links, and opens it again. |
| `ui.py` | Everything the app does apart from drawing the page: the form's defaults, turning the form into settings, reading uploads, the who-is-who and preferences tables, the availability check, and running the scheduler. |
| `app.py` | The app's page, drawn with Streamlit, and how it's started on this computer only. |

### Settings, data and documents
| Path | What it is |
| --- | --- |
| `config/competition.toml` | The competition settings, with a comment on every one. |
| `data/TrampOnline_Sample_Competitors_Not_Encoded.xls`, `data/TrampOnline_Sample_Judges_Not_Encoded.xls` | Sample exports as TrampOnline gives them, with broken accents. The scheduler runs on these. |
| `data/TrampOnline_Sample_Competitors.xls`, `data/TrampOnline_Sample_Judges.xls` | The same samples with the accents correct, to show what the data should look like. |
| `data/created_files/` | The sample's output files, 01 to 15, kept so the tests can check they don't change. |
| `data/Data_Breakdown.md` | Every column in both TrampOnline exports: what it means, its possible values and its type. |
| `data/Programme_Processes_for_Files.md` | Each step of the pipeline and the file it writes, in more detail. |
| `docs/Scheduling_Rules.md` | Every rule the scheduler follows, as agreed, with dates. Read this before changing how anything is scheduled. |
| `docs/Scheduling_Plan.md` | The original plan for matching people and building the schedule, kept for history. |
| `trampoline_scheduler.ipynb` | A notebook that runs the pipeline and shows the results. |
| `Start Scheduler.bat` | Double-click to start the app on Windows. It uses the `.venv` in this folder. |
| `pyproject.toml` | The package, its dependencies and the `app` and `dev` extras, and the test settings. |
| `LICENSE` | The MIT licence. |

### Tests: `tests/`
| File | What it checks |
| --- | --- |
| `conftest.py` | Shared fixtures: the sample folder, and one pipeline run shared by the tests that need it. |
| `test_encoding.py` | Repairing broken accents. |
| `test_levels.py` | Reading levels from both files. |
| `test_flights.py` | Splitting classes into flights. |
| `test_export.py` | The boxes around each flight in the competitor list. |
| `test_people.py` | Matching people on name and club, same names and clubs, the organisers' links, and what each judge can judge. |
| `test_settings.py` | Reading the settings file and rejecting values that can't be used. |
| `test_setup.py` | Set-up at the start of each day. |
| `test_setdown_between_days.py` | Jobs at the end of a day: set-downs, partial set-downs and moves. |
| `test_flight_groups.py` | Merging small flights into flight groups. |
| `test_judging_report.py` | The "do we have enough judges?" report. |
| `test_timetable.py` | Placing flights: times, panels, the break and the goal. |
| `test_day_shape.py` | Elite warm-ups, elite-only afternoons, the end of the last day, and synchro kept apart. |
| `test_last_resorts.py` | A class across the break, and a competitor in two places at once. |
| `test_fixed_classes.py` | Fixing a class's day, time, panel or place in the order. |
| `test_display.py` | The display: when it runs, what else happens during it, and its judges. |
| `test_judging.py` | Filling judging panels, breaks and preferences. |
| `test_preferences.py` | The preference choices, older P and X sheets, and the Excel preferences sheet. |
| `test_medals.py` | The medal count, with guests and open or closed competitions. |
| `test_workbook.py` | The competition workbook's sheets and contents. |
| `test_workbook_layout.py` | The Timetable sheet is drawn without overlapping blocks, with dates and notes, however the competition is set up. |
| `test_plan_file.py` | Saving and opening plans. |
| `test_app.py` | The app: the form, a run through it, and the page itself, driven with Streamlit's test tools. |
| `test_pipeline.py` | The pipeline still produces the committed sample outputs exactly. |

## Development
Run the tests:

```
pytest
```

- **Sample outputs:** `test_pipeline.py` checks that the sample's outputs in `data/created_files/` don't change. If a change is meant to alter an output, regenerate the outputs with `python -m trampoline_scheduler` and commit them with the change.
- **Rule changes:** check `docs/Scheduling_Rules.md` first, and record any new rule there with the date it was agreed.
- **New settings:** add each to `settings.py` (read and checked), to `config/competition.toml` (with a comment), and to the app's form in `ui.py` and `app.py` if organisers change it often.

## Next Major Steps
- **Not started - Anyone:** Let the organisers decide whether classes run after or alongside the elites. Today the scheduler decides, putting qualified judges first. Fixing classes (section 7 of the app) can already keep a class away from the elites by hand.
- **Not started - Anyone:** Let the organisers choose between longer flights and qualified judges on the last day. Today flights only get more time if the judging is no worse.
- **Not started - Anyone:** Test the scheduler against a real past competition, such as ISTO 2026, whose timetable was made by hand. Compare the finishing time, the number of judges, places with a judge below the level needed, and any choices an organiser wouldn't make.
- **Not started - Anyone:** Show the final judge assignment in the judging report (`09_Judging_Report.xlsx`). Today it shows whether there are enough judges before scheduling.
- **Not started - Anyone:** Explain idle panels. Some trampolines sit idle because there aren't enough free judges, or to keep synchro apart, rather than for lack of room. A note saying why would help organisers trust the timetable.
- **Not started - Anyone:** A running order for the display's clubs.
- **Not started - Anyone:** Show the timetable on the app's page, not only in the downloaded workbook.
- **Not started - Anyone:** A hosted version. It would mean uploading real people's names to a server, so it needs a privacy decision first. The app runs locally for this reason.

## Known Issues
None at the moment.

### Fixed
- Flight boxes not fully surrounding a flight, and small categories (one or two competitors) getting no box at all.
- Fadas (ú, É, Í, Ú) and other special characters not being repaired. Broken characters are now decoded rather than looked up in a list.
- The notebook's Excel export failing on pandas 3.
- The pandas warning that its `xlrd` engine for `.xls` files is deprecated. The exports are now read with `calamine`.
- Two different people with the same name and club were merged into one, or the second judge was dropped. They're now kept apart, linked by level and flagged.
