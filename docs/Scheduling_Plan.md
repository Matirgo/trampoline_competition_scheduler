# Scheduling Plan

These notes were moved from `trampoline_scheduler.ipynb` unchanged, when the notebook's code moved into the `trampoline_scheduler` package. The competitor master rows, synchro partner column, name and club matching and the `pref_` columns described below are now built by `trampoline_scheduler/people.py` and written to `data/created_files/07_People.csv`, with anything unmatched listed in `08_Match_Report.csv`. Everything planned here, and much more, is now built: see the README for what the scheduler does and `docs/Scheduling_Rules.md` for the rules it follows.

## Merging Competitor Data with Judging Data
To this point, two major files have been created.

1. A stylised .xlsx file containing the competitor list across all disciplines, in all levels and categories, organised alphabetically and into flights.

2. A .csv file that is organised in the same manner as above with flight information included.

There is a separate judging dataset that contains the details of those same competitors, however, there is no common primary key that links the two together. Good thing we have a dysfunctional *"ID"* column ey? Anyway, the best current solution to match competitors with their judging capabilities may be to restructure the competitor dataset so that each competitor only has one entry to themselves, as opposed to having one for each discipline they signed up for, and then append their judging details to that master row.

**Key Considerations:**
- Structure of the competitor master row.
    - **ClassName & Discipline**
        - As all disciplines will be merged into one, there will be multiple *"discipline"* columns as well as multiple *"ClassName"* columns. To get around this, the *"ClassName"* column may be appended with the discipline designation, resulting in four unique ClassName columns, namely:
            - *"ClassName TRI"*
            - *"ClassName DMT"*
            - *"ClassName TUM"*
            - *"ClassName TRS"*
        - This makes the original *"ClassName"* and *"Discipline"* columns redundant, so they may be removed in place of these new ones.
        - Should any given column be empty, then it will be known that the competitor is not competing in that discipline.
    - **Flights**
        - Flights will also have to be matched to these new columns, so they can be split as follows:
            - *"flight TRI"*
            - *"flight DMT"*
            - *"flight TUM"*
            - *"flight TRS"*
        - Once again, the original *"flight"* column will become redundant.
    - **Synchro**
        - Synchronised trampoline is a unique category as it contains details on two competitors as opposed to just one. Based on the previous modifications, the logic to store information on the synchronised category is present, however, there may be bugs when trying to showcase pairings and the clubs they represent, as well as correctly accounting for this in judging availability. A possible solution would be to create a new column titled *"Synchro Pair"*, which would contain the current value of the synchro pair in the *"Name"* column. It will then remain possible to export synchro pairing to Excel files.
            - Considerations may have to be made for the pair's names. Since there would be two identical entries, perhaps only the first entry may be added to the final Excel, while the second is dropped?
- Merging the judging data.
    - **Lack of a Primary Key**
        - In both the competitor and judging datasets, there is an *"ID"* column. Shame they don't match up with each other. Anyway, the best form of confirming identities would be to match full names and clubs together. If a competitor and judge share the same full name and club, it is very likely that that is the same person. A check should be done in advance to look for any entries that share the same details in those two areas, and these should be flagged to the user.
            - If there are no instances of entries having identical names and clubs, data can be matched normally.
            - If there is an instance or multiple instances of entries having identical names and are part of the same club, merge all other bits of data and inform the user of the clash. Ask them to resolve it and find out who's who, and provide a .csv file with the unmatched information for them to match manually. The resulting file can be used in future steps.
            - If there is a competitor with no corresponding judging entry, flag it to the user but proceed as normal without merging any data to the row.
                - This is a strange occurence, as every entry should have a corresponding judging entry even if that entry states that the person cannot do any form of judging.
            - If there is a judge with no corresponding competitive entry, flag it to the user. Input the judge's name and club into the first columns and proceed as normal from there.
                - This is a more likely occurence.
    - **Preference Functionality:**
        As many of us know, not all judges are built the same. Some are speed demons, and some are stumps of wood rooted into a forest and unable and/or unwilling to move at a reasonable pace. With this in mind, it is likely that competition organisers may want to indicate their preferences for certain judges being on or not on panels as certain types of judges. For example, if there is a category that the competition organisers know will take a while, they likely wouldn't want to put a slow chair on that panel. To allow the organisers to indicate such preferences, new columns should be added for the dataset. These go by the same name as the judging columns that indicate which judging types the judges can already do, but have "pref_" prefixed to them. These are as follows:
        - pref_recorder
        - pref_marshal
        - pref_judge_form
        - pref_judge_difficulty
        - pref_judge_synchro
        - pref_judge_hd
        - pref_judge_time
        - pref_judge_chair
        - pref_judge_dmt
        - pref_judge_tum

        For the organisers to indicate preference, or lackthereof, they may either:
        - Leave the cell blank, indicating no preference.
        - Mark the cell as 0, indicating low priority for that judging type for this judge.
            - Do not put this judge on a panel in that role unless absolutely necessary.
        - Mark the cell as 1, indicating high priority for that judging type for this judge.
            - Put this judge on a panel in that role!

        This should allow competition organisers that extra bit of customisation and input in the makeup of their panels, while still being able to make use of the automated scheduling functionality. Of course, they may completely bypass this system or input values for everyone, in any case the programme will still work, adapting to the organiser(s).

## Scheduling a Competition
It is finally time to start scheduling the competition. Based on our data, we should have a master dataset that contains information on every entry in the competition. Each row contains information on what they individual will be competing in, what they will be judging, their weekend availability, and preferences for judging as indicated by the organiser(s). To break down the code and make the implementation simpler, there will be multiple blocks of code that will be responsible for organising competitons of various lengths and including different disciplines. Before this is done, however, an algorithm needs to be developed to organise judging panels alongside competitor panels.

### Organising Judging Panels
Based on the entry information, the following code will go through each fligh
- Pick out the number of panels for the competition (start with 1 for testing, then up it to 2).
    - Add a second check that asks how many of those panels are "Ultimates".
        - Elites and Elite-Pros may only be on the Ultimate.
- Allow for the optional merging of categories and levels.
    - See if any similar level categories could be merged into one flight. For example, elite and elite-pro are commonly merged, or the same level men and women can be merged.
        - Check if the same level plus the other category of that level <= 12.
            - If so, merge them.
            - Else, don't merge them.
        - Check if different adjacent levels combined are <= 12.
            - If so, merge them.
            - Else, don't merge them.
    - Can prioritise one over the other and use flags to prevent doubling.

Trying to minimise number of judges used:
- Get a list of all available judges for each category.
- Assign your chairs across all categories, starting with the highest and working your way down to the lowest.
    - For 1 panel:
        - Find cohort of judges for each type of judging (Chair, Tariff, Execution) at each level.
            - Remove their entries for the level that they compete at.
        - Find the judge with the highest number of entries across everything.
            - For each level they are in, and for each judging role they can cover, increment those counters by one.
        - Find the next judge with the highest number of entries, but skip them if they would compete in the same category.
        - Create an algorithm that would focus on getting the judging entries up to what they need to be.
        - NOTE:
            - Use the same Chair except for their own competing category. Repeat for all other judging types.
            - Should only need two sets of chairs and tariff judges, better yet, make them swap

MISC:
- Based on the number of simultaneous panels (start with two), compare elite-pro with the next highest level category happening simultaneously. Is it possible to build a full panel, starting with a Chair, then difficulty, then execution judges?
    - If so, fantastic, go over the categories and assume that they are taking place simultaneously. Remove available judges should those specific combinations exist.
