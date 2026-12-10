# Processing of Files

Every step below is run by `python -m trampoline_scheduler`, using the modules in `trampoline_scheduler/`:

| Step | Output | Module |
| --- | --- | --- |
| Data Import and Mojibake Fixes | 01, 02 | `load.py`, `encoding.py` |
| Data Type Adjustments | 03 | `load.py` |
| Organisation | 04 | `organise.py` |
| Competitor List | 05 | `export.py` |
| Flights | 06 | `flights.py` |
| People and Match Report | 07, 08 | `people.py` |
| Flight Groups and Judging Report | 09, 10 | `flight_groups.py`, `judging_report.py` |
| Timetable | 11 | `timetable.py` |
| Judging Panels | 12, 13 | `judging.py` |
| Competition Workbook | 14 | `workbook.py` |

## Data Import
The programme will first import an Excel (.xls) file from TrampOnline. In the code, this is named as: **"TrampOnline_Sample_Competitors_Not_Encoded.xls"**.
- There is a **"TrampOnline_Sample_Competitors.xls"**, which contains the correctly encoded characters, however, as this is not what TrampOnline will output, this is only used to provide an example of what the data should look like.
- There is also a file named **"TrampOnline_Sample_Judges_Not_Encoded.xls"**, with the correctly encoded alternative being **"TrampOnline_Sample_Judges.xls"**.

## Mojibake Fixes
The programme will convert the .xls file into a .csv file with a similar name: **"01_TrampOnline_Sample_Competitors.csv"**, after fixing the garbled characters. The same is done with the judging dataset, which is named **"02_TrampOnline_Sample_Judges.csv"**.
- To fix the garbled characters and return them to normal, each broken sequence is turned back into its original bytes and decoded as UTF-8 again (`encoding.py`). This covers every accented character, including all fadas, without listing each one by hand.
- This file is then read into the programme as a Pandas data frame.

## Data Type Adjustments
The **"01_TrampOnline_Sample_Competitors.csv"** file will be sanity checked, and its data will be type converted into more appropriate data types for working with the data. A .csv file of this is created and outputted as: **"03_Updated_Sample_TrampOnline_Data.csv"**.

## Organisation
The newly created **"03_Updated_Sample_TrampOnline_Data.csv"** will be assigned as the new data frame. It will then be sorted by discipline, levels within the discipline, competitor name, and finalyl competitor club, before being outputted as **"04_Organised_Sample_TrampOnline_Data.csv"**.
- LORE: I couldn't figure out for a while why this file wasn't encoding data properly, until I realised I had another output in the code that overwrote this file and didn't have an encoding designation. It made me think of coconuts.
    - See *"coconut.jpg"* in the Team Fortress 2 files.

## Competitor List
The **"04_Organised_Sample_TrampOnline_Data.csv"** will be used to create the first organised .xlsx file titled **"05_Grouped_Competitors_by_Discipline.xlsx"**. It's an Excel file that will contain between 1 - 4 sheets, depending on the categories that competitors have signed up for, and have them spread out across a number of flights that was deemed appropriate for the number in the category.

## Flights
The same **"04_Organised_Sample_TrampOnline_Data.csv"** will then be used to apply the correct flight numbers to the competitors, and to remove any duplicates that may occur (this code can create such duplicates). The updated .csv file will be almost identical, with the exception of the *"flights"* column containing the correct flight numbers for the competitors. This will be saved as **"06_Organised_Sample_TrampOnline_Data_with_Flights.csv"**.

## People
The **"06_Organised_Sample_TrampOnline_Data_with_Flights.csv"** and **"02_TrampOnline_Sample_Judges.csv"** files are matched on name and club, giving one row per person in **"07_People.csv"**. Each row has a *"ClassName"* and *"flight"* column per discipline (TRI, DMT, TUM and TRS), the *"Synchro Pair"*, what the person can judge, and blank *"pref_"* columns for the organisers. Synchro entries are split so both partners appear. Judge levels use the same scale as competitor levels, from 1 (Novice) to 6 (Elite-Pro).

## Match Report
Anything that couldn't be matched cleanly is listed in **"08_Match_Report.csv"**, for the organisers to check:
- competitors with no judging entry, with a suggested match if a judge in the same club has a very similar name;
- judges with no competition entry;
- the same name and club entered twice in one discipline, or twice in the judge file;
- classes with no level, such as Disability, which are sorted into levels by hand;
- synchro gymnasts entered in levels more than one apart, such as Levels 1 and 3. They are still scheduled, but the organisers decide whether to allow it.

## Flight Groups
The people from **"07_People.csv"** are put into flight groups: a class with all of its flights, or small classes merged into one flight (see `docs/Scheduling_Rules.md`). Each flight group is judged by the same judges throughout. Every flight is listed in **"10_Flights.csv"**, with its entries in competing order and the judge level it needs. It is written last, because competitors who judge later that day move to the front of their flight.

## Judging Report
The flight groups and the panels in `config/competition.toml` give **"09_Judging_Report.xlsx"**, which answers "do we have enough judges?" before any scheduling. It has four sheets:
- **Summary:** the competition settings, judges available each day, the range of judges who could fill each role in each discipline, and any shortages.
- **By Class:** one row per class or merged flight and role, with the judges needed, how many are qualified (leaving out the class's own competitors and anyone not available on a competition day), whether that is *OK*, *No spare* or *Short*, and how many are one level below.
- **Judges:** what each judge can do and on which days.
- **Checks:** anything to look at, such as unclear availability or a discipline with entries but no panel.

## Timetable
The flight groups are placed on the panels for each day, following `docs/Scheduling_Rules.md`, giving **"11_Timetable.csv"**. It has one row per activity: set-up (on the first day unless it was done the day before, and on a later day only after a set-down the night before), the general warm-up, each flight's warm-up and competing time, the break and the warm-up after it, set-down (on the last day, and on any other day the organisers ask for it), and, at the end of the last day, free bouncing and the medal ceremony. Anything that couldn't be placed is listed as *Not placed*.

## Judging Panels
Every place on every flight group's panel is filled (see `docs/Scheduling_Rules.md`), giving **"12_Judging_Panels.csv"**: one row per place, with the panel, the flight group, its times, the role and the judge. The *Note* column flags any judge below the level needed, not signed up for the role, or left without a break, and any place nobody could take. **"13_Judges.csv"** has one row per judge per day, with what they judge and whether they get a break. The rows for a day are that day's paid lunches. Organiser preferences come from `data/judge_preferences.csv` if it exists: a copy of **"07_People.csv"** with the *"pref_"* columns filled in works.

## Competition Workbook
Everything the organisers hand out goes in **"14_Competition_Workbook.xlsx"**, with four sheets in this order:
- **Timetable:** each day as a grid of panels and 5-minute rows, with every flight's warm-up and competing time.
- **Judges:** the paid-lunch count, things to check, every panel with its judges, and every judge's day.
- **Competitors:** every flight in running order, then everyone A to Z.
- **Medals:** when the medal ceremony is, and how many gold, silver and bronze medals to order, for each day and each class.

## Medals
**"15_Medals.csv"** has one row per class, with its day, flight group, entries, guests and the gold, silver and bronze medals it needs. The rules are in `docs/Scheduling_Rules.md`.
