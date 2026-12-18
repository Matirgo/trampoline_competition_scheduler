# Processing of Files

Every step below is run, in this order, by `python -m trampoline_scheduler` (or the app's **Make the timetable** button), using the modules in `trampoline_scheduler/`. Each step starts from the file the step before it saved, so any file can be opened and checked on its own. The rules behind every step are in `docs/Scheduling_Rules.md`.

| Step | Output | Module |
| --- | --- | --- |
| Data Import and Mojibake Fixes | 01, 02 | `load.py`, `encoding.py` |
| Data Type Adjustments | 03 | `load.py` |
| Organisation | 04 | `organise.py` |
| Competitor List | 05 | `export.py` |
| Flights | 06 | `flights.py` |
| People and Match Report | 07, 08 | `people.py` |
| Judging Report and Flight Groups | 09, 10 | `judging_report.py`, `flight_groups.py` |
| Timetable | 11 | `timetable.py` |
| Judging Panels | 12, 13 | `judging.py`, `preferences.py` |
| Medals | 15 | `medals.py` |
| Display Judges | 16 | `display.py` |
| Competition Workbook | 14 | `workbook.py` |

The workbook (14) is written last, because it shows the medals (15) and the display's judges (16) too.

## Data Import
The programme first imports the Excel (.xls) files from TrampOnline. In the sample, the competitor file is **"TrampOnline_Sample_Competitors_Not_Encoded.xls"**.
- There is a **"TrampOnline_Sample_Competitors.xls"**, which contains the correctly encoded characters. As this is not what TrampOnline outputs, it's only there to show what the data should look like.
- The judge file is **"TrampOnline_Sample_Judges_Not_Encoded.xls"**, with the correctly encoded alternative being **"TrampOnline_Sample_Judges.xls"**.

In the app, the uploaded files are read straight away with the same steps, up to step 06 and the people, so the page can show who is who, the judge preferences and who's available each day before anything is scheduled.

## Mojibake Fixes
The programme converts each .xls file into a .csv file with a similar name, **"01_TrampOnline_Sample_Competitors.csv"** and **"02_TrampOnline_Sample_Judges.csv"**, after fixing the garbled characters.
- To fix the garbled characters, each broken sequence is turned back into its original bytes and decoded as UTF-8 again (`encoding.py`). This covers every accented character, including all fadas, without listing each one by hand.
- The file is then read into the programme as a pandas data frame.

## Data Type Adjustments
**"01_TrampOnline_Sample_Competitors.csv"** is sanity checked, and its columns are given more appropriate data types. The result is **"03_Updated_Sample_TrampOnline_Data.csv"**. Exactly duplicated rows are reported.

## Organisation
**"03_Updated_Sample_TrampOnline_Data.csv"** is sorted by discipline, level within the discipline, category, competitor name and finally club, giving **"04_Organised_Sample_TrampOnline_Data.csv"**.
- LORE: I couldn't figure out for a while why this file wasn't encoding data properly, until I realised I had another output in the code that overwrote this file and didn't have an encoding designation. It made me think of coconuts.
    - See *"coconut.jpg"* in the Team Fortress 2 files.

## Competitor List
**"04_Organised_Sample_TrampOnline_Data.csv"** is used to create **"05_Grouped_Competitors_by_Discipline.xlsx"**: one sheet per discipline that has entries (1 to 4 sheets), with each category spread across as many flights as it needs and a box around every flight.

## Flights
**"04_Organised_Sample_TrampOnline_Data.csv"** is then given each competitor's flight number, and any duplicate rows this creates are removed. The result is **"06_Organised_Sample_TrampOnline_Data_with_Flights.csv"**, which is the same apart from the *"flight"* column.

## People
**"06_Organised_Sample_TrampOnline_Data_with_Flights.csv"** and **"02_TrampOnline_Sample_Judges.csv"** are matched on name and club, giving one row per person in **"07_People.csv"**.
- **Columns:** each row has a *"ClassName"* and *"flight"* column per discipline (TRI, DMT, TUM and TRS), the *"Synchro Pair"*, what the person can judge, and blank *"pref_"* columns for the organisers' preferences.
- **Synchro:** entries are split so both partners appear.
- **Levels:** judge levels use the same scale as competitor levels, from 1 (Novice) to 6 (Elite-Pro).
- **People sharing a name and club:**
  - A name and club entered twice in one discipline is taken as two different people.
  - People who share a name and club are linked to judges by level: the highest-level competitor with the highest-level judge, and with the same level, the first in each file.
  - The second person with a name and club is shown as "Ann Byrne (2)".
- **The organisers' links:** in the app, they can change who is who, and their links are used here instead of the name and club.

## Match Report
Anything that couldn't be matched cleanly is listed in **"08_Match_Report.csv"**, for the organisers to check:
- competitors with no judging entry, with a suggested match if a judge in the same club has a very similar name;
- judges with no competition entry;
- people sharing a name and club, and how they were linked;
- any link the organisers chose that couldn't be used;
- classes with no level, such as Disability, which are sorted into levels by hand;
- synchro gymnasts entered in levels more than one apart, such as Levels 1 and 3. They are still scheduled, but the organisers decide whether to allow it.

## Flight Groups
The people are put into flight groups: a class with all of its flights, or small classes merged into one flight. Each flight group is judged by the same judges throughout. Classes fixed to different days are never merged.

Every flight is listed in **"10_Flights.csv"**, with its entries in competing order and the judge level it needs. It's written after the judging panels, because competitors who judge later that day move to the front of their flight.

## Judging Report
The flight groups and the panels in the settings give **"09_Judging_Report.xlsx"**, which answers "do we have enough judges?" before any scheduling. It has four sheets:
- **Summary:** the competition settings, the judges available each day, the range of judges who could fill each role in each discipline, and any shortages.
- **By Class:** one row per class or merged flight and role. It shows the judges needed and how many are qualified, leaving out the class's own competitors and anyone not available on a competition day. It then says whether that is *OK*, *No spare* or *Short*, and how many are one level below.
- **Judges:** what each judge can do and on which days.
- **Checks:** anything to look at, such as unclear availability or a discipline with entries but no panel.

## Timetable
The flight groups are given a day, then placed on the panels, giving **"11_Timetable.csv"**, with one row per activity:
- **On the timetable:**
  - set-up, when the day has it on the timetable
  - the general warm-up
  - each flight's warm-up and competing time on its panel
  - the lunch break, the Elite Walkout and the warm-up after the break (not needed when only the elites compete after it, when trampolines at least one away from them get free bouncing)
  - the display's set-up, warm-up, display and set-down, and free bouncing on any trampolines allowed during them
  - any end-of-day job (set-down, partial set-down or a move)
  - on the last day, free bouncing, set-down and the medal ceremony
- **Notes with no times:** set-up done before a day, and jobs done after it.
- **Dates:** with the first day's date, every row has a *"Date"* column.
- **Not placed:** anything that couldn't be placed is listed as *Not placed*.
- **Fixed classes:** the organisers' fixes are placed first: a day, a time or window, a panel, or a class to follow. A fix that can't be kept goes to the nearest time that works, and is listed in the things to check.

## Judging Panels
Every place on every flight group's panel is filled, giving **"12_Judging_Panels.csv"**: one row per place, with the panel, the flight group, its times, the role and the judge.
- **Notes:** the *Note* column flags any judge below the level needed, not signed up for the role, left without a break or marked Last resort, and any place nobody could take.
- **Each judge's day:** **"13_Judges.csv"** has one row per judge per day, with what they judge and whether they get a break. The rows for a day are that day's paid lunches.
- **Preferences:** in the app, they come from the preferences table or the Excel preferences sheet. On the command line, they come from `data/judge_preferences.csv` or `data/judge_preferences.xlsx`, if one exists, or `--preferences`.
  - For each judge and role, the choice is Always choose first if possible, Prefer, Normal, Last resort or Never. Older sheets with P and X still work.
  - The app's preferences sheet, or a copy of **"07_People.csv"** with the *"pref_"* columns filled in, both work.
- **Judges below the level needed:** used as a last resort unless the organisers rule them out. Then the competition is planned a second time with them allowed, and the two are compared in the things to check.

## Medals
**"15_Medals.csv"** has one row per class, with its day, flight group, entries, guests and the gold, silver and bronze medals it needs. Guests get medals only if the organisers choose. In a closed competition, a *"Closed Entries"* column counts each class's entries from the closed clubs, and the medals follow the ceremonies chosen: open, closed, or both.

## Display Judges
When there's a display, **"16_Display_Judges.csv"** has one row per display judging place:
- **Columns:** the head judge first, then the others, with each one's name, club, what they compete in, the level they judge up to, and any note.
- **Blank places:** left empty when the organisers chose to fill them in by hand.
- **Flags:** a judge from a club in the display, used because there was no one else.

## Competition Workbook
Everything the organisers hand out goes in **"14_Competition_Workbook.xlsx"**, with seven sheets in this order:
- **Timetable:** each day, with its date, as a grid of panels and 5-minute rows.
  - **Flights:** every flight's warm-up and competing time.
  - **Across the panels:** set-up, warm-ups, the break, the Elite Walkout, the display (with its clubs), set-down and the medal ceremony.
  - **Notes:** jobs outside competition time are notes under each day.
- **Timetable - Saturday, Timetable - Sunday...:** with two or more days, a sheet for each day, the same as the full timetable but with only that day, and its panel headings pinned.
- **Judges:** the paid-lunch count, things to check, every panel with its judges, and the display's judges.
- **Judges' Days:** every judge's day.
- **Running Order:** each panel's flights in the order they run, panels side by side.
- **Classes:** every class from the lowest level to the highest, with its competitors.
- **Competitors A to Z:** everyone A to Z.
- **Medals:** when the medal ceremony is, how medals are awarded, and how many gold, silver and bronze medals to order, for each day and each class.
