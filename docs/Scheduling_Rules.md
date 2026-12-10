# Scheduling Rules

The rules the scheduler follows, agreed on 8 December 2026. They build on the ideas in `Scheduling_Plan.md`. Every number below is a default that the organisers can change in `config/competition.toml`.

**Status:** these are built:
- the settings
- flight merging (`10_Flights.csv`)
- the "do we have enough judges?" report (`09_Judging_Report.xlsx`)
- a first timetable (`11_Timetable.csv`)
- the judging panels (`12_Judging_Panels.csv`) and the judges each day (`13_Judges.csv`)
- the competition workbook (`14_Competition_Workbook.xlsx`)
- the medal count (`15_Medals.csv`)
- a class's flights across the break, and the last resort of a competitor in two places at once (10 December 2026)

## The Competition Day
- A competition runs for one day, two days (Saturday and Sunday), or three (Friday evening, Saturday and Sunday).
- Each day has a start and end time. Nobody competes during:
  - set-up at the start of the day (default 30 minutes). **When set-up is needed** (agreed 10 December 2026):
    - the first day has set-up, unless it's done the day before. Then the organisers leave it out (`setup = false`), and the day starts with the general warm-up
    - a later day only has set-up if the trampolines were set down at the end of the day before. Usually they stay up overnight, so later days start with the general warm-up
  - the general warm-up after set-up (default 30 minutes)
  - the break (default 60 minutes, usually 30 or 60)
  - the warm-up after the break (default 15 minutes)
  - set-down straight after the last flight, on the last day (default 15 minutes, 15 to 30)
  - **Set-down between days** (agreed 10 December 2026): usually the trampolines stay up between days, so earlier days have no set-down. The organisers can ask for one after a particular day (`setdown = true` on that day), and choose how long it takes (`setdown_minutes`, 5 to 30, default the usual set-down), as it can be a smaller job. It goes straight after that day's last flight.
  - on the last day only, the medal ceremony straight after set-down (default 30 minutes, 30 to 60, `medal_ceremony_minutes`). It ends the competition, however many days it runs, and ends at the last day's end time.
- There is one break a day, around the middle. The scheduler places it between 12:00 and 13:30 unless the organisers set a time.
- **Elite Walkout** (added 9 December 2026): on a day with individual Elite or Elite-Pro and a break, every Elite and Elite-Pro competitor walks out straight after the break (default 5 minutes, `elite_walkout_minutes`, 0 for none). The first elite flight warms up straight after the walkout, while every other panel has its warm-up after the break. Elite and Elite-Pro usually follow each other on one panel, rarely two.
  - A day with elites but no break, such as a Friday evening, has no walkout, and that is flagged.
- **Elites at the end of the day:** ideally the elites compete on their own, with every other class finished before the break. If that can't be done, other classes run alongside the elites. Only as a last resort do other classes carry on after the elites finish. Each case is flagged. The break can move within its allowed times to help.
- A day can have no break, such as a Friday evening. It then has no warm-up after the break either.
- Every time on the timetable is on a 5-minute mark (10:00, 10:05, 10:10 and so on). Clean times matter more than squeezing every minute.
- **As early as possible:** delays are common, so everything goes as early in the day as the judges allow, and spare time is left at the end of the day.
- **The end of the last day** (agreed 10 December 2026, with "fewest judges"): the medal ceremony ends at the day's end time, straight after set-down. If competing finishes early, flights get a bit more time first, up to 3 minutes per competitor, as long as the judging, the elites, the last resorts and synchro work at least as well as at the preferred time. Any time still left after the last flight is free bouncing on every panel, before set-down. With "finish earliest", set-down and the ceremony follow the last flight straight away.
- **Synchro apart from individual trampoline** (agreed 10 December 2026): ideally no synchro flight runs, warm-up included, while an individual trampoline flight is running. Plans keeping them apart are tried alongside the others, and one running them together only wins when it works better for the judges, the elites or the day. That is flagged.

## Panels
- There are usually 1 to 5 trampoline panels. DMT and tumbling each have their own panels, running alongside the trampolines, if the competition has them at all.
- The organisers say which trampolines are Ultimates. These are the best trampolines, usually at one end of the hall. Any panel can take any level, but Elite-Pro and Elite go on an Ultimate first, then Advanced.

## Flights
- A class of up to 15 competitors is one flight. Larger classes are split into flights of at most 12, as even in size as possible.
- Small flights can be merged, keeping to the flight cap of 12:
  - genders can be mixed freely
  - a flight can have at most two levels, and they must be next to each other
  - a merged flight needs judges for its higher level
  - a merge is only made if every role on the merged flight still has enough qualified judges who aren't competing in it. For example, if the only Elite-Pro DD competes in DMT Level 5, DMT Levels 5 and 6 aren't merged.
  - the organisers can keep any class, or a whole discipline, from being merged (`keep_separate`)
  - only classes that are a single flight are merged. Classes split into several flights, and classes without a level such as Disability, stay as they are.
  - classes fixed to different days are never merged
  - both genders of the same level are merged first. After that, the merge that gives the fullest flight goes first.
- A class, or a merged flight, is a **flight group**. It keeps the same judges throughout, so the judges report, the timetable and the judging panels all work from flight groups.
- There are no qualifying rounds or finals. Each competitor competes twice (set and voluntary) in their flight's block.

## How the Timetable Is Built
- **Days:** each flight group is given a day first. On each day, elite groups are placed first, straight after the walkout. Then the other groups are placed one at a time on the panel where they can start soonest, lowest levels first, filling any gaps. A group's flights run back to back on one panel, with the same judges.
- **Enough judges:** a group only starts once enough qualified judges are free to staff its panel alongside the panels already running, counting each role and the fact that a person holds one place at a time. Otherwise it waits for a later slot. A shortage a class would have even on its own, such as too few Elite-Pro judges, doesn't hold it back.
- **Shared competitors:** strict level order can get stuck on clashes between shared competitors. So a few orders that keep levels within about two of each other are also tried, and the best plan is kept. The orders are fixed, so the same files always give the same timetable.
- **Trampolines used** (`trampolines_to_use`):
  - **"all"** (default) uses every trampoline. With 4 or more, one is kept free for free bouncing (`free_bouncing`), unless the day needs it. The free one is the highest-numbered trampoline that isn't an Ultimate, and it shows on the timetable as *Free bouncing*.
  - **A number** uses exactly that many.
  - **"fewest"** uses as few as fit. It needs fewer judges at once but makes a tighter day, so it's an option rather than the default.
- DMT and tumbling always use all their panels.
- **"Fewest judges":** flights get `preferred_minutes_per_competitor` (default 2.5), and no more, so spare time is left at the end of the day. Every allowed trampoline count is tried first. Only if none fits does it go lower, down to `minutes_per_competitor`, and that is reported as a tight day.
- **"Finish earliest":** flights get `minutes_per_competitor` and the plan that finishes first is kept.
- **Ultimates:** in both cases, Elite and Elite-Pro off an Ultimate counts against a plan, as does Advanced, but less. On a day with Elite or Elite-Pro, lower levels keep off the Ultimates.
- **Breaks:** a day whose flights all finish before the break has no break.
- **A class across the break** (agreed 10 December 2026): a single flight never runs across the break, but a class's flights may be split around it, for example flight 1 before the break and flight 2 after. It's allowed but not preferred, so it's only used when the class doesn't fit otherwise. The flights before the break end as close to it as they can, and the class's next flight goes first on the same panel after the break, with the same judges. Each split is noted at the top of the timetable.
- **When a day doesn't fit,** the scheduler tries, in order:
  1. the preferred time per competitor
  2. less time per competitor, reported as a tight day
  3. the last resort: a competitor in two places at once (see Timetable Rules)

  At each step it tries without splitting a class around the break before splitting one. Anything that still can't fit is reported as *Not placed*.

## Flight Timing
- Each flight has its own warm-up straight before it competes, on its own trampoline (default 15 minutes, usually 10 to 20). That trampoline is not free for anything else at the time.
- **Elite warm-up** (agreed 10 December 2026): Elite and Elite-Pro flights warm up 5 minutes longer than the others, up to 20 minutes: 10 becomes 15, and 15 becomes 20. The hour a flight may take includes it.
- Competing time is about 2 minutes per competitor, covering both routines, rounded up to the next 5 minutes.
- Flights get the preferred time per competitor, and each level above Novice 4% more again, so Elite-Pro gets 20% more than Novice. Spare time is not used to stretch flights; it is left at the end of the day for delays, except on the last day (see The Competition Day). When panels are tight, flights get less.
- A flight takes at most an hour, warm-up included.
- Fitting everything into the day comes first. Anything that can't fit is reported.

## Timetable Rules
**Must**
- Everything fits in the day.
- Nobody competes in two places at once, including both synchro partners.
- **Synchro gymnasts in two entries** (agreed 10 December 2026): a gymnast may be in the same synchro level twice, with different partners. Being in two different levels is rare, and they should be at most one level apart. Levels further apart are flagged in `08_Match_Report.csv` for the organisers to decide on, but not blocked.

**Should, where possible**
- Elite-Pro and Elite on an Ultimate, then Advanced.
- Levels in a sensible order, lowest first.
- Someone who competes and then judges goes first in their flight, so they're free sooner.

**Last resort, flagged when used:** a competitor in two places that overlap, such as flight 1 of one class and flight 3 of another, starting at the same time. They compete first in one flight and last in the other, so their own routines don't overlap. They should also be free for both warm-ups. If they can't be, that is flagged too.
- It's only used once less time per competitor doesn't fit the day either.
- Everyone does their first routine in order, then their second, so the scheduler works out when each of the competitor's four routines happens and checks that none of them overlap.
- **Warm-ups** (agreed 10 December 2026): the two warm-ups shouldn't overlap, and the competitor shouldn't be competing in one flight while the other warms up. The scheduler tries for that first. If it can't be done, the warm-ups overlap and that is flagged too.
- A competitor can be in two places with only one other flight at a time, and each flight has only one competitor fixed first and one fixed last. Two entries in the same merged flight, such as a synchro gymnast with a partner in each of two levels, aren't two places.
- They stay first and last even when other competitors are moved to the front because they judge later.

### Days
- The scheduler chooses each class's day, unless the organisers fix a class to a day.
- Lower levels go earlier and higher levels later.
- **Two-day competitions:** individual trampoline on the first day, synchro usually on the second.
- **Three-day competitions:** Elite and Elite-Pro on the second day, and possibly Advanced. Intermediate Women is often the largest class, so it often goes on the second day too, where there's room.

## Judging Panels

### Panel make-up
| | CJP | DD | Execution | HD | Time of Flight | Desync | Marshal | Manual Scorekeeper | Digital Scorekeeper |
|---|---|---|---|---|---|---|---|---|---|
| **Trampoline (TRI)** | 1 | 1 (2 allowed) | 4 (up to 6) | 2 | 0 (optional) | | 1 | 1 | 1 |
| **Synchro (TRS)** | 1 | exactly 2 | 4 (up to 6) | 2 | 0 (optional) | 3 (2 to 4) | 1 | 1 | 1 |
| **DMT** | 1 | 1 (2 allowed) | 4 (up to 6) | none | none | | 1 | 1 | 1 |
| **Tumbling (TUM)** | 1 | 1 (2 allowed) | 4 (up to 6) | none | none | | 1 | 1 | 1 |

- Any level's panel can be changed. For example, some competitions like two DD judges at Elite.
- More than 4 Execution judges is rare, so it is only used when the organisers ask for it.
- Time of Flight is rare but available as an option.
- **Open roles:** anyone can be Time of Flight, Marshal or Scorekeeper. The organisers choose, for each role, whether to use everyone in the judge file or only those who signed up. Time of Flight defaults to everyone, because TrampOnline rarely has those sign-ups.
- **Scorekeepers:** both are recorders, two per panel. TrampOnline's recorder answer is "Manual", "Computer" or "Either". Manual scorekeepers are drawn from Manual and Either, digital ones from Computer and Either.

### Who can judge what
**Must**
- A class keeps the same judges for every one of its flights. A trampoline can have different judges across the day.
- A judge holds one role on a panel for all its flights. They can take a different role on a different panel later.
- No one judges their own class, e.g. someone in Novice Men can't judge Novice Men. They can judge any other class that isn't running while they compete.
- Nobody judges two panels at once, or judges while they compete or warm up.
- Judges must be available that day, from their TrampOnline availability.

**Allowed:** judging your own club's competitors, and judging straight after competing.

### Choosing judges
- Judges the organisers marked "prefer" (`pref_` value 1) go in first.
- Gaps are filled with the judges who have the most availability.
- Judges marked "avoid" (`pref_` value 0) are only used when needed.
- Expect judge numbers to be low, so judges are reused many times.
- The organisers choose the goal: use the fewest judges each day (default), or finish as early as possible.
- Where possible, every judge gets at least one panel off while panels are running. The lunch break doesn't count. A judge can opt to judge all day.
- **Last resort, flagged when used:** if there truly aren't enough qualified judges, use underqualified ones as little as possible, starting one level below the level needed.
  - Keep CJPs qualified first, then DDs, then Execution, then HD.
  - HD has no level in TrampOnline, and HD judges usually cope well at higher levels.

### How judges are chosen
- **When a judge is busy:** a judge is on a panel from 5 minutes before the group's first flight competes (`judge_assembly_minutes`, when judges assemble) to its last flight's end, including warm-ups between its flights. They are busy while their own flight warms up and competes.
- **Order of filling:** roles are filled in order: every CJP, then every DD, Execution, HD, Desync, Time of Flight, Marshal, then scorekeepers. That's what keeps CJPs the most likely to be fully qualified, then DDs, and so on. Within a role, the group with the fewest possible judges goes first.
- **Picking a judge for each place:**
  - "prefer" goes first, and "avoid" only when needed
  - with "fewest judges", someone already judging that day goes first; otherwise the least busy
  - a judge whose own TrampOnline preferred role matches
  - a judge not far above the level needed, saving the top judges for the top levels
- **If nobody fits,** the scheduler tries, in order:
  1. a qualified judge, even if that leaves them without a break
  2. one level below, then two, and so on, for CJP, DD and Execution. For roles without a level, it tries someone who didn't sign up.
  A place nobody can take is left empty and reported.
- **What counts as a break:** at least 30 minutes off (`judge_break_minutes`) while panels are running, outside lunch. Competing isn't a break. Nobody needs one until they're busy for 2 hours or more that day.
- **Judging shapes the timetable.** The timetables that fit the day are compared on how well their panels can be filled, and the best is kept:
  - an empty place counts most
  - then each level below the level needed (CJP most, then DD, then Execution)
  - then a judge not signed up for their role, then a judge left without a break
  - with "fewest judges", every person judging counts a little
  - each other class running alongside the elites counts a little, and each finishing after them a little more, but less than a judge below level, so qualified panels still come first

  In the sample, this took the day from 3 empty places and 10 judges below level to no empty places and 4 Execution judges one level below.
- **Competing order:** competitors who judge later that day go to the front of their flight.

### Organiser preferences
- Organisers can give preferences in `data/judge_preferences.csv`, or another file with `--preferences`.
- The file needs Name and Club columns, plus any `pref_` columns. The easiest way is to copy `07_People.csv`, fill in the `pref_` columns and save it under that name.
- Each cell is 1 (prefer), 0 (avoid) or blank.
- `pref_judge_dmt` and `pref_judge_tum` apply to any role on those panels.
- `pref_all_day` = 1 means the judge is happy to judge all day with no break.

### Paid lunch
Everyone on a panel gets the same paid lunch, however much they judged. `13_Judges.csv` has one row per judge per day, so the rows for a day are that day's paid lunches. The count is also shown when the scheduler runs.

## Medals
Agreed on 10 December 2026.
- Each class gives at most one gold, one silver and one bronze. A class with only two entries gives gold and silver, and a class with one gives gold.
- A class is its own medal group even when it is merged into a flight with other classes. For example, if Novice Men, Novice Women, Intermediate Men and Intermediate Women, with three each, were merged into one flight, they would still need 12 medals.
- Guests don't count. They don't take a medal, and a class of two members and a guest gives gold and silver only.
- A synchro pair needs a medal for each gymnast, so every synchro place needs two medals.
- **Ceremony** (agreed 10 December 2026): one medal ceremony for the whole competition, at the very end of the last day, straight after set-down, ending at the day's end time. It takes 30 to 60 minutes (default 30), and the last day keeps room for it.

## Outputs
1. **"Do we have enough judges?" report** (`09_Judging_Report.xlsx`), a separate file written before scheduling:
   - **Summary:** headline counts and any shortages.
   - **By Class:** for each class and role, the judges needed, qualified, and one level below.
   - **Judges:** what each judge can do.
   - **Checks:** anything to look at, such as unclear availability.
2. **The competition workbook** (`14_Competition_Workbook.xlsx`), with each sheet in this order:
   The look follows the timetables organisers already use (ISTO 2026): Arial, bold labels and thick borders. Every panel has its own colour, which is used for its timetable column, its judging panels and its flights. Competing is the darker shade and warm-up the lighter one.
   1. **Timetable:** each day as a grid, with panels across and 5-minute rows down.
      - Each flight's warm-up and competing time is a block on its panel, in the panel's colour, with its times, number of competitors and minutes each.
      - Set-up (if the day has one), the general warm-up, the lunch break, the Elite Walkout, the warm-up after lunch, set-down (if the day has one) and, on the last day, free bouncing and the medal ceremony run across every panel.
      - A trampoline kept for free bouncing is shaded.
      - Anything to check, such as a tight day, is listed at the top.
   2. **Judges:**
      - the paid-lunch count for each day
      - "Things to check": how many places use a judge below the level needed, and that panels are kept qualified before keeping the number of judges down
      - each day's panels by discipline, each with its roles across (CJP, Ex1 to Ex4, DD, HD1, HD2 and so on) and each judge's name and club, with flagged judges highlighted, a Note row where needed and empty places in red
      - every judge's day, and whether they get a break
   3. **Competitors:**
      - a card for every flight group, by day and discipline, with each flight's panel and times and its competitors in competing order
      - every competitor A to Z, with their day, warm-up and competing times, panel and place in the order
   4. **Medals:** the medal ceremony's time, the medals to order for each day, then each day's classes by discipline, with their entries, guests and the gold, silver and bronze each needs.
