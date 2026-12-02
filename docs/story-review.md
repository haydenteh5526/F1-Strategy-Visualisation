# Story review against the Message and Visualization Design Plan (issue #18)

Evidence is recomputed from `data/processed/austria-2026/` and `docs/pit-vsc-exploration/`.

| # | Question | Main message on the page | Evidence |
| --- | --- | --- | --- |
| 1 | Which tyre sequences did the drivers use? | Every driver made 2 stops except HAM and LEC (3); only they used Soft | stint table |
| 2 | How do lap times and consistency compare in normal racing? | ANT typical 71.64 s, RUS 71.66 s, VER 71.76 s, HAM 71.89 s, HAD 71.91 s, LEC 71.95 s; spread is not a ranking of strategy | 361 pace-eligible laps; matched windows kept separate with sample counts (n) and tyre-age differences |
| 3 | How does lap time vary with tyre age? | Tyre age counts laps, not wear; sparse stints support no trend | stint-context table (recorded vs eligible laps, start and end age) |
| 4 | Which pit visits overlap a VSC? | 3 pit stops carry a VSC flag; only 1 (HAM, lap 25, 21.2 s) overlaps the VSC; ANT lap 24 ended 0.132 s before it began, too close to call | `pit_event_comparisons.csv`, session-clock windows |
| 5 | What do the laps around each VSC show? | 25 laps affected (21 of them not pit laps); slowest HAD lap 25 at 100.5 s against a 71.8 s normal-lap median; a ringed lap can finish outside the shaded zone | affected laps, 361-lap median |
| Extra | Positions through the race | RUS won; the selected drivers finished RUS 1, VER 2, ANT 3, HAM 5, HAD 6, LEC 8 | final lap positions |

## Plan check of the merged dashboard (7 November 2026)

Each design card's intended message was compared with the live page on main `c88a1fe`. These were missing or only implied, and are now stated from the data:

| Card | Added |
| --- | --- |
| 1 Tyre stints | "Two bars of the same colour in a row are two different sets": a pit stop starts a new stint even on the same tyre (ANT, Hard twice) |
| 2 Matched pace | The Mercedes contrast as the takeaway: whole race ANT 0.018 s faster than RUS; matched laps ANT 0.155 s slower on Medium in laps 1–20 (16 pairs) and 0.883 s faster on Hard in laps 61–71 (11 pairs, tyres 8 laps younger) |
| 3 Tyre age | HAM's used Soft set: recorded tyre age 3 laps on the first lap of the stint (FastF1 counts that lap, so this is not the age when fitted), 15 normal laps from a 17-lap stint. The stint table now shows the descriptive change per tyre lap (stints with at least five normal laps and two tyre ages), with a caption that it is not a wear rate |
| 4 Pit/VSC clock | Seconds from the nearest VSC for every non-overlapping visit (ANT lap 24: 0.132 s; ANT lap 51: 48.957 s) |
| 5 Event context | The first car to finish a lap can differ from lap to lap |
| All views | A line under each view naming the teams shown and the source |

The pick of each example is computed, not typed in: the matched takeaway uses the team-mate pair whose windows (5+ pairs each) differ most, and the tyre example uses the longest stint on a used set. Both change with the team filter.

No new data was needed. Everything above comes from the prepared files already in the repository.

## Wording rules applied

- Describe what the data shows; no "best strategy", no causal tyre wear, no live gaps.
- One term per idea: "lap-boundary interval" (seconds behind the first car to finish the lap), "normal racing lap" for pace-eligible laps, "recorded tyre age" for laps on a set.
- Stint, compound, tyre age, pace eligibility, VSC and lap-boundary interval are explained in each view's guide box and in Key terms.
- Sources, units and filtering context appear in the page's Sources and About the data sections and under every static export.

## Audience feedback (#8)

No audience session records were kept. The dashboard on main was demoed to peers, but their responses were not written down, and #8 was closed as not planned on 19 November 2026 because audience evidence is no longer required for the submission. Apart from the lecturer's comment described [below](#simplification-after-the-lecturers-feedback), no change to the dashboard is attributed to audience feedback. The chart order, wording and supplementary positions view are the team's current choices, based on the design plan and code review. The event takeaway selects the slowest VSC-affected non-pit lap shown. With all teams selected, that was Hadjar's lap 25 (100.460 s). Some affected laps were close to the 71.809 s normal-racing median. Hadjar's lap 24 took 72.139 s. This is a wording and evidence check, independent of audience feedback.

## Simplification after the lecturer's feedback

After the in-class demo, the lecturer said the Virtual Safety Car chart and some other charts were too confusing to read. No notes beyond that comment were kept. The team took the pit-stop chart (Chart 4) to be the most confusing and redesigned it; other charts were simplified. The numbers the dashboard shows are unchanged.

| Chart | What changed |
| --- | --- |
| 4 Pit visits and the Virtual Safety Car | Redesigned. Both Virtual Safety Cars sit on one shared clock, so their lengths compare, each with a heading giving its length and the number of pit stops near it. One row per stop near it, named by driver and lap, with a "What happened" column beside it in plain words (for example "⚠ Left the pits 0.132 s before it started · too close to call") instead of badges placed around the bar; on a phone the label goes under its row. Ticks read "100 s before", "start" and "50 s after". The whole-race strip was removed, because Chart 1 already shows every pit stop. Review found that with one team selected the takeaway said no car was in the pit lane during a Virtual Safety Car, although Hamilton was; it now speaks only of the selected drivers' pit visits, and the summary gives their whole-race total and says the chart shows only the visits near each Virtual Safety Car |
| 5 Laps around each Virtual Safety Car | The lecturer identified this chart as especially difficult to read. The default compares lap times in two panels, one per period. The dashed line is labelled with the typical normal lap, and the slowest lap in each panel is named with its lap number. The Race position and Gap at lap end options each replace both panels with the same measure and give a takeaway from the selected drivers. All three views place dots at lap finish times. Affected-lap rings appear in the lap-time view |
| 2 Matched race windows | Rows name both drivers ("Antonelli vs Russell"), each result reads "0.155 s slower · 16 pairs", and the two sides of zero are labelled "first driver faster" and "first driver slower". The static export keeps the A − B version |
| 3 Tyre age | A line joins laps next to each other on the same set. Where laps were left out, a dotted line crosses the gap instead, and hovering over it names the laps and why (21 Virtual Safety Car laps, 4 yellow-flag laps and 6 deleted lap times leave gaps inside a stint); a key under the chart explains solid, dashed and dotted lines. A second set of the same tyre has a dashed line and is labelled "(2nd set)". Labels move until they overlap no other label or dot, and a label that had to move up or down has a thin line in its tyre colour back to the end of its line |
| All | "Virtual Safety Car" and driver surnames instead of "VSC" and three-letter codes. Guide boxes on Charts 1 to 4 and the positions view are cut to one or two lines |

Whether viewers now find these charts clearer has not been tested.

### Reading checks for the five primary views

These were prepared for the sessions and are kept in case the team collects responses later. The starting point was merged main `60007cc`. Record the actual commit and filters used in each session. Use these checks when interpreting the viewer's first answer.

| View | What to listen for | Static output to recheck if the explanation changes |
| --- | --- | --- |
| Tyre sequences | A pit stop can start a new set of the same compound. The bar length counts race laps. | `stint-timeline.png` |
| Pace | The overview compares eligible laps across the race. A matched point compares teammates on the same race laps and compound. The count is the number of pairs. | `pace.png`, `pace-matched.png` |
| Tyre age | Recorded age counts laps on the set. A used set can start a stint above age one. | `tyre-age.png` |
| Pit visits and the VSC clock | A lap flag and an overlap are distinct. An overlap means the car spent time in the pit lane during the recorded VSC. | `pit-vsc/pit-status-windows.png`, `positions.png` (pit markers) |
| VSC event context | An affected lap can finish after the yellow zone. The bottom row measures seconds behind the first car to finish that same lap. | `pit-vsc/vsc-lap-times.png`, `pit-vsc/positions-and-intervals.png`, `vsc.png`, `positions.png` |

The guide review also clarified zero overlaps when a team filter is active and identified which rows retain markers for pit-entry and pit-exit laps. These are corrections to how the guides describe the displayed data.

### How to use the session notes

1. Use the [session template](audience-feedback/SESSION_TEMPLATE.md) and link each completed anonymous record from the [design rationale](design-rationale.md). Keep each viewer's first answer separate from any help. Record the commit or exact export shown.
2. Review the five primary views against what people actually understood. Prioritise confusion that changes the conclusion: matched pairs versus a whole-race comparison, tyre age versus wear, flagged laps versus recorded pit/VSC overlap, and same-lap intervals versus live gaps.
3. Record a decision for each material observation. If the wording or layout stays as is, say why. If it changes, name the affected report figure or export so issue #19 can recheck it.

| View and session record | What the viewer said or did | Change, keep or defer, and why | Affected dashboard text or figure | Follow-up check and result |
| --- | --- | --- | --- | --- |
| None recorded (#8 closed as not planned) | | | | |

With no recorded responses, there are no audience-driven decisions to link, so none are deferred either. If responses are collected later, record them here first. If audience-driven changes affect a chart or caption, verify it at the affected widths, recheck the corresponding static output under #19, and update the coursework report and Submission Checklist.
