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
- days and dates, set-up and end-of-day jobs for every day (18 December 2026)
- who is who for people sharing a name and club, and P / X judge preferences with a strength (18 December 2026)
- organisers fixing classes and making the timetable again (18 December 2026)
- the display and its judges (`16_Display_Judges.csv`, 18 December 2026)
- the preference choices, elite-only afternoons, the walkout choice, judges below their level, and medals for guests and closed competitions (18 December 2026)

## The Competition Day
- A competition runs for one day, two days (Saturday and Sunday), or three (Friday evening, Saturday and Sunday).
- Each day has a start and end time. Nobody competes during:
  - set-up at the start of the day (default 30 minutes, 5 to 180). **When set-up is needed** (agreed 10 December 2026, changed 18 December 2026): the organisers choose for each day: set-up on the day, done before the day, or not needed.
    - by default the first day has set-up on the day, and a later day has it only after an end-of-day job the day before. Usually the trampolines stay up overnight, so later days start with the general warm-up
    - after a partial set-down or a move, the organisers decide whether the next day needs set-up, as sometimes it does and sometimes it doesn't
    - set-up done before the day takes no competition time. It is a note on the timetable, and the day starts with the general warm-up
  - the general warm-up after set-up (default 30 minutes)
  - the break (default 60 minutes, usually 30 or 60)
  - the warm-up after the break (default 15 minutes). **Not needed when only the elites compete after lunch** (agreed 18 December 2026): then every trampoline at least one away from the elites is open for free bouncing while they compete. With the elites on trampoline 1, trampoline 2 stays closed and the rest are open.
  - set-down straight after the last flight, on the last day (default 15 minutes, 5 to 180)
  - **The end of a day** (agreed 10 December 2026, extended 18 December 2026): usually the trampolines stay up between days, so earlier days have no set-down. After any day but the last, the organisers can ask for a full set-down, a partial set-down or a move of the equipment (`setdown = true`, `setdown_kind`), in their own wording (`setdown_label`), taking 5 to 180 minutes (`setdown_minutes`, default the usual set-down). On the competition day, it goes straight after that day's last flight. Done after competing is over (`setdown_when = "after"`), it takes no competition time and is a note on the timetable.
- **Days and dates** (agreed 18 December 2026): the organisers choose 1 to 7 days (default 1) and the day of the week for each. The suggested days are Saturday; Saturday and Sunday; Friday to Sunday; then back through the week. Days must be consecutive, and Sunday to Monday counts. Days that aren't consecutive need `[competition] days_not_consecutive = true` (a checkbox in the app), and the app then asks about set-down and set-up for each gap. With `[competition] first_date`, each day's date is written in the workbook and the timetable file.
  - on the last day only, the medal ceremony straight after set-down (default 30 minutes, 30 to 60, `medal_ceremony_minutes`). It ends the competition, however many days it runs, and ends at the last day's end time.
- There is one break a day, around the middle. The scheduler places it between 12:00 and 13:30 unless the organisers set a time.
- **Elite Walkout** (added 9 December 2026): on a day with individual Elite or Elite-Pro and a break, every Elite and Elite-Pro competitor walks out straight after the break (default 5 minutes, `elite_walkout_minutes`: the organisers choose whether there is one and how long, 5 to 15 minutes, or 0 for none, agreed 18 December 2026). With no walkout, the elites still go first after the break. The first elite flight warms up straight after the walkout, while every other panel has its warm-up after the break. Elite and Elite-Pro usually follow each other on one panel, rarely two.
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
- Judges the organisers marked P (prefer) go in first.
- Gaps are filled with the judges who have the most availability.
- Judges marked X (avoid) are only used when needed, or, with a high strength, only as a last resort or never.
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

### Judges below the level needed (agreed 18 December 2026)
- The organisers choose whether a CJP, DD or Execution place may go, as a last resort, to a judge below the level the class needs (`[judging] allow_below_level`, default true).
- With false, such a place is left empty and flagged. "Things to check" then compares the plan with what allowing them would give: empty places, places with a judge below the level, people judging, and each day's finishing time.

### Organiser preferences
- Organisers mark preferences in the app, or in the Excel preferences sheet it gives, or in `data/judge_preferences.csv` (or `.xlsx`), or another file with `--preferences`. A copy of `07_People.csv` with the `pref_` columns filled in still works.
- For each judge and role, the organisers choose (agreed 18 December 2026, replacing P and X with a strength):
  - **Always choose first if possible:** chosen first whenever they can take the place.
  - **Prefer:** chosen before judges with no preference.
  - **Normal:** no preference, the same as blank.
  - **Last resort:** only used once every other way of filling the place has been tried, including a judge a level below.
  - **Never:** never used, even if that leaves the place empty.
- **Judging** (`pref_judging`) applies to every role. `pref_judge_dmt` and `pref_judge_tum` apply to any role on those panels. When several apply, Never wins, then Last resort, then Always, then Prefer.
- **All day** (`pref_all_day`) = Yes means the judge is happy to judge all day with no break.
- Older sheets still work: P (or 1, yes) is Prefer and X (or 0, no) is Last resort, and with a strength of 100, P is Always and X is Never. A Judge ID column tells apart two judges with the same name and club.
- **The order judges are listed in** (agreed 18 December 2026): A to Z by name, then club, then whoever competes at a lower level, then whoever can judge less. Judges the same on all four are flagged, as they can't be told apart.

### Display (agreed 18 December 2026)
- A display: clubs perform a routine and are marked on how nice and inventive it is. Each club has at most one entry, and not every club enters. TrampOnline doesn't export it, so the organisers tick the clubs. It's optional (`[display] enabled`), and usually in three-day competitions or longer, but any competition can have one.
- **When:** on the day the organisers choose (default the last day). With a start time (`start`, when the display itself starts), it goes then. Otherwise it's at the end of the day, just before set-down (on the last day, before set-down and the medal ceremony). With "finish earliest", it follows the last flight straight away.
- **How long:** the display is a fixed length (`minutes`) or a length per club (`minutes_per_club`, 5 to 15). Its warm-up, if any, is the same (`warmup_minutes`, up to 60, or `warmup_minutes_per_club`, 1 to 15, rounded up to 5 minutes). Display set-up and set-down are 0 to 60 minutes, in 5s.
- **The floor:** nothing else happens during the display itself. For its set-up, warm-up and set-down, the organisers choose (`*_floor`): nothing else (`closed`, default), free bouncing on chosen trampolines (`free_bouncing`, with `*_trampolines`), or competing carries on (`competing`). The lunch break never overlaps it.
- **Judges:** anyone in the judge file who is there that day, whatever they signed up for. A separate panel: it doesn't count towards using as few judges as possible.
  - The organisers choose how many (`judges`, head judge included), and whether they're picked (`judge_choice = "random"`) or left blank to fill in by hand (`"blank"`).
  - The head judge is the organisers' choice (`head_judge`), or the most experienced: the highest level they compete or judge at, not necessarily both.
  - The rest are picked at random, each time taking whoever adds most variety: a new club, men and women, a new discipline (such as only DMT or tumbling), a new level, and people who only judge.
  - Nobody from a club in the display, unless there's no other way. Then it's flagged. `judge_seed` picks again.

### Fixed classes (agreed 18 December 2026)
- After seeing a timetable, the organisers can fix any class, then make the timetable again. A merged flight with the class in it is fixed the same way. In the settings file it's a `[[fixed]]` block.
- What can be fixed, each optional:
  - the day (`day`)
  - an exact start (`start`), or the earliest and latest start (`not_before`, `not_after`). The organisers choose whether this is when the class starts competing (`time_is = "competing"`, default) or warming up (`"warmup"`).
  - the panel (`panel`, such as `"Trampoline 2"`)
  - a class it follows (`after`): straight after it on the same trampoline (`after_how = "next"`), or any time once it has finished competing, on any trampoline (`"later"`, default)
- Classes fixed at a time are placed first, earliest first. A class that follows another is placed once that one is.
- **A fix that can't be kept** (in the lunch break, the panel taken by another fixed class, a competitor needed elsewhere): the class goes at the nearest time that works, and it's flagged ("Fix not kept"). Keeping fixes counts for more than an Execution judge one level below, but never more than leaving a place empty. The break is placed to keep fixed times where it can.
- Fixes for a class that isn't in the competition, or that follows a class on another day, are flagged.

### Who is who (agreed 18 December 2026)
- The two TrampOnline files share no ID, so a judge is the competitor with the same name and club.
- A name and club entered twice in one discipline (not synchro, which allows several partners) is two people. Their entries are shared out in file order.
- With more than one competitor or judge sharing a name and club, they are linked by level: the highest-level competitor with the highest-level judge (CJP, DD or Execution), and so on. With the same level, the first in each file go together.
- Every such link is flagged for the organisers to check, along with close spellings in the same club, and they can change any link in the app. The second person with a name and club is shown as "Ann Byrne (2)".

### Paid lunch
Everyone on a panel gets the same paid lunch, however much they judged. `13_Judges.csv` has one row per judge per day, so the rows for a day are that day's paid lunches. The count is also shown when the scheduler runs.

## Medals
Agreed on 10 December 2026.
- Each class gives at most one gold, one silver and one bronze. A class with only two entries gives gold and silver, and a class with one gives gold.
- A class is its own medal group even when it is merged into a flight with other classes. For example, if Novice Men, Novice Women, Intermediate Men and Intermediate Women, with three each, were merged into one flight, they would still need 12 medals.
- Guests don't count. They don't take a medal, and a class of two members and a guest gives gold and silver only. The organisers can choose to give guests medals too (`[medals] guests_get_medals`, agreed 18 December 2026).
- **Open and closed competitions** (agreed 18 December 2026): a competition is fully open (every club can medal, the default) or closed, with the organisers choosing the clubs in the closed category (`competition`, `closed_clubs`). For a closed competition they choose the ceremonies (`ceremonies`):
  - one per class, open: every club can medal
  - one per class, closed: only the closed clubs can medal, so a class may need fewer medals
  - two per class, one open and one closed: each gives its own medals, so the count can double. The organisers choose whether both give medals or only one (`medals_for`), as the other may present something else instead.
  - The closed results count only the closed clubs' entries.
- A synchro pair needs a medal for each gymnast, so every synchro place needs two medals.
- A synchro pair with a guest in it is a guest entry (agreed 18 December 2026), even if TrampOnline only marked that gymnast as a guest in another entry.
- **Ceremony** (agreed 10 December 2026): one medal ceremony for the whole competition, at the very end of the last day, straight after set-down, ending at the day's end time. It takes 30 to 60 minutes (default 30), and the last day keeps room for it.

## Outputs
1. **"Do we have enough judges?" report** (`09_Judging_Report.xlsx`), a separate file written before scheduling:
   - **Summary:** headline counts and any shortages.
   - **By Class:** for each class and role, the judges needed, qualified, and one level below.
   - **Judges:** what each judge can do.
   - **Checks:** anything to look at, such as unclear availability.
2. **The competition workbook** (`14_Competition_Workbook.xlsx`). The look follows the timetables organisers already use (ISTO 2026): Arial, bold labels and thick borders, with headings capitalised in UK English. Every panel has its own colour, used for its timetable column, its judging panels and its flights. Competing is the darker shade and warm-up the lighter one. The sheets, in order (agreed 18 December 2026):
   1. **Timetable:** each day, with its date, as a grid with panels across and 5-minute rows down.
      - Each flight's warm-up and competing time is a block on its panel, with its times, number of competitors and minutes each.
      - Set-up, the general warm-up, the lunch break, the Elite Walkout, the warm-up after lunch, the display (with its clubs in its own block), set-down and, on the last day, free bouncing and the medal ceremony run across every panel.
      - Free bouncing is shaded: a trampoline kept free, trampolines open while only the elites compete, and any allowed during the display's set-up, warm-up or set-down.
      - Jobs outside competition time are notes, and anything to check is listed at the top.
      - A one-day timetable keeps its panel headings pinned while scrolling. With two or more days the full timetable isn't pinned, as Excel can only pin one set of rows per sheet, and the first day's headings would sit over the second day.
   - **Timetable - <day>** (agreed 18 December 2026): with two or more days, each day also has its own sheet straight after the full timetable, the same but with only that day and its things to check, and its panel headings pinned.
   2. **Judges:** the paid-lunch count, things to check, each day's panels by discipline with each judge's name and club (flagged judges highlighted, empty places in red), and the display's judges.
   3. **Judges' Days:** every judge's day: their panels, minutes, whether they get a break, and what they compete in.
   4. **Running Order:** each day's panels side by side, one column per panel, with its flight groups in the order they run and their competitors in competing order.
   5. **Classes:** every class from the lowest level to the highest, with its day, panel, times and competitors, so competitors can find themselves.
   6. **Competitors A to Z:** every competitor, with their day, warm-up and competing times, place in the order, class and panel.
   7. **Medals:** the medal ceremony's time, how medals are awarded, the medals to order for each day, then each class's entries, guests, closed entries (in a closed competition) and medals.
3. **The display's judges** (`16_Display_Judges.csv`), when there is a display: one row per place, with the role (head judge first), the name, club, what they compete in, the level they judge up to, and any note, such as a judge from a club in the display.
