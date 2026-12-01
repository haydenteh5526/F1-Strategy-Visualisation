# Usability, accessibility and static-export check (issue #19)

Technical checks only. They do not replace the audience sessions in #8.

## Tested

| Item | Version |
| --- | --- |
| Browser | Microsoft Edge 155 (Chromium, headless, Playwright) |
| App | Streamlit 1.66.0, Altair 6.3.0, pandas 2.3.3, Python 3.12.3 |
| Replay script tests | Node.js 24 |
| Date | 22 October 2026 |

## Results

| Check | Result |
| --- | --- |
| Layout at 420, 700, 1000 and 1500 px wide, all six views plus the "Matched race windows" chart on view 2 | 28 of 28 clean on 19 November 2026 (`python scripts/check_layouts.py`, headless Chromium): each check waits for its chart to draw and fails if no chart can be inspected; no clipped chart text, no sideways page or chart scroll, every pill badge's label inside its pill, and at least three badges inspected on the pit view. Review of PR #32 showed two false passes in the first version of the script (a pit badge shrunk to 1 px, and an empty chart drawing); both now fail. The rerun found and fixed three defects: at 420 px the clock axis title "Seconds since this VSC started (0 = the moment it started)" ran 5–6 px past the pit and event views and the event key's first line cut off "71.8 s" (below 640 px the title is now "Seconds since the VSC started" and the key splits after "lap"; a test in `tests/test_replay.py` checks both widths); and at every width the matched chart's rotated "A − B" axis title sat 2 px past its left edge (the dashboard chart now has 8 px of left padding; the static export is unchanged). Rerun on 30 November 2026 after the chart simplification: 28 of 28 clean, with the same script run in Microsoft Edge (Chromium-based), because the bundled Chromium is not installed on that machine. Rerun three times on 30 November 2026 after the pit-stop redesign: every pit, event, tyre and other chart view was clean at every width, but the script found no chart for "Matched race windows" in 1 to 3 of its four widths per run, at different widths each time. That chart was unchanged in this round and drew within 3 seconds on six repeated loads at 420 px, so the misses look like a timing problem in the script rather than in the dashboard; this is not yet fixed. Rerun twice on 1 December 2026 after the tyre-age view gained dotted gap lines, a key and label pointers: 27 of 28 clean, then 28 of 28 clean (the first run's one miss was not recorded) |
| Pit-clock badge (fixed 7 November 2026) | The Antonelli badge text ran past its pill ("TOO CLOSE TO CAL") because the pill was sized for 11 px text while the label style draws 12 px. Pills are now measured at 12 px, and the static views re-measure once the web font has loaded |
| Narrow screens | Tyre panels switch to one column; pit-clock, event and tyre labels wrap or flip instead of running off the edge |
| Keyboard | Arrow buttons are reachable with Tab and work with Enter; named "Previous chart" and "Next chart" |
| Visible focus | 3 px white outline on buttons and controls |
| Reading order and headings | Browser accessibility tree checked: H1 page title first, then H2 chart question, H3 guide boxes and sections, H4 table titles; no level skipped. The earlier banner image role that hid the H1 was removed |
| Screen readers | Every chart frame has a text description; page language is set |
| Colour is not the only cue | Team-mates use circle/triangle or solid/dashed; tyres carry S/M/H letters; each pit visit has a plain-words result beside it; Virtual Safety Car laps carry rings and labels; on the tyre-age view a second set of the same tyre is dashed and labelled "(2nd set)", laps left out are a dotted line, and a key explains the three line styles |
| Contrast | Small text at least 4.5:1; every team colour and all three tyre colours at least 3:1 on both the dark and white surfaces (automated test, no allowance), also at the opacity each mark is drawn with. All data marks are now fully opaque; the pale range bars on the pace view keep a solid full-colour outline, so their edges meet 3:1. Pale Virtual Safety Car shading is background, always labelled ("Virtual Safety Car", or its phases "Starts", "Ending" and "Racing again"), and is not counted as a data mark. Medium (amber) was 2.17:1 on white and the light-mode Mercedes green 2.82:1, so both were darkened (Medium `#cc8400`, light green `#199e70`). Review of PR #37 found the tyre-age view's dotted gap lines drawn at 80% opacity, which put Medium at 2.41:1 and Hard at 2.64:1 on white; they are now fully opaque (3.06:1 and 3.59:1), and a test composites every line and dot the dashboard draws on that view over both surfaces |
| Reduced motion | No running animations; charts are drawn at once with full information |
| Static exports | All six PNGs re-exported with source, filtering and unit notes under each title; checked for legibility on 19 November 2026 (labels clear of the data, legends, units and sources on each). Agreement with the dashboard is tested view by view on the rendered marks, so a lap hidden by a chart filter is caught (`tests/test_export_agreement.py`): stint boundaries and compounds, pace medians and middle-half ranges with lap counts, all 361 tyre-age dots, positions and the 14 pit markers, the two VSC bands and all 21 non-pit VSC-affected laps match the values the dashboard draws. The matched-pace export shares its chart function with the dashboard and is checked against the exploration tables in `tests/test_matched_dashboard.py` |

Automated checks live in `tests/test_accessibility.py` and `tests/test_replay.py`; the browser layout audit is `python scripts/check_layouts.py` (it starts the app itself; add `--json results.json` to keep the per-view results).

## Remaining limitations

- Fixed 7 November 2026: tyre-age export labels now sit clear of every dot and label inside their panel, with a thin leader line where a label moved; matched-pace "n" labels just left of zero move to the far side so they no longer cross the zero line; the VSC export draws normal laps smaller so the VSC laps stand out. Tests check all three.
- VSC export: normal-pace dots still overlap each other; read exact values from the dashboard view.
- VSC export: normal laps were enlarged on 16 November 2026 (marker area 45, VSC laps 110) so team-mates' circles and triangles stay distinguishable; driver identity also comes from colour and the legend.
- Tyre-age export label spacing is computed from Arial Bold 11 px widths (about 5.1 px a character, with margin), and the test checks those computed boxes rather than the rendered text. On a machine whose renderer substitutes a wider font, labels could still touch dots; re-export and check the image there.
- Contrast was computed from the colours used, not measured from screenshots.
- Not tested: real screen readers, Safari/Firefox, touch devices, printed output.
